"""
web_app.py
==========
Flask-based web server for the Web Crawler & Mini Search Engine.

Replaces the Tkinter GUI (main.py) with a browser-based interface.

Endpoints:
  GET  /                         → serve SPA (index.html)
  POST /api/crawl/start          → start crawl
  POST /api/crawl/stop           → stop crawl
  GET  /api/crawl/status         → crawl status & stats
  GET  /api/stream               → SSE log stream
  POST /api/search               → keyword search
  POST /api/index/save           → persist index to disk
  POST /api/data/reset           → clear all indexes
  GET  /api/skillmap/summary     → stats cards
  GET  /api/skillmap/roles       → indexed roles list
  GET  /api/skillmap/analyze     → skill demand for a role
  GET  /api/skillmap/cooccurrence→ co-occurrence pairs for a role
"""

import sys
import os
import json
import queue as stdlib_queue
import threading
import time
import webbrowser

# ---------------------------------------------------------------------------
# Ensure the project root is on sys.path
# ---------------------------------------------------------------------------
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from flask import Flask, Response, request, jsonify, send_from_directory

from crawler.crawler_manager import CrawlerManager
from search.search_engine import SearchEngine
from indexer.skill_index import SkillIndex
from search.skill_ranker import SkillRanker
from utils.config import (
    DEFAULT_MAX_DEPTH,
    DEFAULT_MAX_PAGES,
    DEFAULT_NUM_WORKERS,
    SKILLMAP_SEED_URLS,
    SKILLMAP_CRAWL_PRESETS,
    SKILLMAP_ROLE_PRESETS,
)

# ---------------------------------------------------------------------------
# Flask app
# ---------------------------------------------------------------------------
app = Flask(
    __name__,
    static_folder=os.path.join(PROJECT_ROOT, "ui", "web"),
    static_url_path="/static",
)

# ---------------------------------------------------------------------------
# Shared application state (lives for the lifetime of the process)
# ---------------------------------------------------------------------------
_ui_queue: stdlib_queue.Queue = stdlib_queue.Queue()
_crawler: CrawlerManager | None = None
_search_engine: SearchEngine | None = None
_skill_index: SkillIndex = SkillIndex()
_ranker: SkillRanker = SkillRanker(_skill_index)
_is_crawling: bool = False
_state_lock = threading.Lock()

# Accumulate stats for the status bar
_stats = {
    "pages_crawled": 0,
    "keywords_indexed": 0,
    "status": "Ready — Enter a seed URL and click Start Crawling.",
    "adaptive": "",
}

# ---------------------------------------------------------------------------
# Routes — serve the SPA
# ---------------------------------------------------------------------------


@app.route("/")
def index():
    web_dir = os.path.join(PROJECT_ROOT, "ui", "web")
    return send_from_directory(web_dir, "index.html")


@app.route("/static/<path:filename>")
def static_files(filename):
    web_dir = os.path.join(PROJECT_ROOT, "ui", "web")
    return send_from_directory(web_dir, filename)


# ---------------------------------------------------------------------------
# SSE — real-time log stream
# ---------------------------------------------------------------------------


def _sse_event(data: str, event: str = "message") -> str:
    """Format a single SSE event."""
    lines = [f"event: {event}"]
    for line in data.splitlines():
        lines.append(f"data: {line}")
    lines.append("\n")
    return "\n".join(lines)


@app.route("/api/stream")
def stream():
    """Server-Sent Events endpoint — drains ui_queue and pushes to browser.

    The generator reads the module-level _ui_queue object directly.  We never
    replace that object — crawl_start() drains it in-place — so this reference
    is always valid for the lifetime of the server process.
    """

    def generate():
        yield _sse_event("connected", event="open")
        while True:
            try:
                msg = _ui_queue.get(timeout=0.5)   # plain global — object never changes
                if msg == "__CRAWL_DONE__":
                    _on_crawl_finished()
                    yield _sse_event(
                        json.dumps({"type": "done", "stats": _stats}),
                        event="crawl_done",
                    )
                elif msg.startswith("[Stats]"):
                    _stats["adaptive"] = msg
                    yield _sse_event(msg, event="stats")
                else:
                    yield _sse_event(
                        json.dumps({"msg": msg, "tag": _auto_tag(msg)}),
                        event="log",
                    )
                    if _is_crawling and _crawler:
                        _stats["pages_crawled"] = _crawler.pages_crawled
                        _stats["keywords_indexed"] = _crawler.indexer.total_keywords
            except stdlib_queue.Empty:
                yield _sse_event("ping", event="heartbeat")

    return Response(
        generate(),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


# ---------------------------------------------------------------------------
# Crawl endpoints
# ---------------------------------------------------------------------------


@app.route("/api/crawl/start", methods=["POST"])
def crawl_start():
    global _crawler, _search_engine, _is_crawling, _stats
    # NOTE: _ui_queue is intentionally NOT replaced — we drain and reuse the
    # same object so the already-running SSE generator keeps a valid reference.

    data = request.get_json(force=True)
    seed_url = (data.get("seed_url") or "").strip()
    if not seed_url:
        return jsonify({"ok": False, "error": "Seed URL is required."}), 400

    try:
        max_depth = int(data.get("max_depth", DEFAULT_MAX_DEPTH))
        max_pages = int(data.get("max_pages", DEFAULT_MAX_PAGES))
        num_workers = int(data.get("num_workers", DEFAULT_NUM_WORKERS))
    except (ValueError, TypeError):
        return jsonify({"ok": False, "error": "Depth, Pages, Workers must be integers."}), 400

    if any(v < 1 for v in (max_depth, max_pages, num_workers)):
        return jsonify({"ok": False, "error": "Depth, Pages, Workers must be ≥ 1."}), 400

    strict_domain = bool(data.get("strict_domain", True))
    filter_irrelevant = bool(data.get("filter_irrelevant", True))

    # Drain any leftover messages from a previous crawl so the log starts clean
    drained = 0
    while not _ui_queue.empty():
        try:
            _ui_queue.get_nowait()
            drained += 1
        except stdlib_queue.Empty:
            break

    with _state_lock:
        if _is_crawling:
            return jsonify({"ok": False, "error": "A crawl is already running."}), 409

        # Reuse the same _ui_queue object — never replace it
        _crawler = CrawlerManager(_ui_queue, num_workers=num_workers, skill_index=_skill_index)

        started = _crawler.start(
            seed_url,
            max_depth,
            max_pages,
            strict_domain=strict_domain,
            filter_irrelevant=filter_irrelevant,
            use_selenium=False,
            reset_skill_index=False,
        )
        if not started:
            return jsonify({"ok": False, "error": "Invalid seed URL."}), 400

        _search_engine = SearchEngine(_crawler.indexer)
        _is_crawling = True
        _stats.update(
            {
                "pages_crawled": 0,
                "keywords_indexed": 0,
                "status": f"Crawling… seed: {seed_url}",
                "adaptive": "",
            }
        )

    return jsonify({"ok": True})


@app.route("/api/crawl/stop", methods=["POST"])
def crawl_stop():
    """Stop the running crawl.  Called without holding _state_lock to avoid
    deadlocking with threads that write to the UI queue inside the lock."""
    crawler_ref = _crawler  # read global reference without locking
    if crawler_ref:
        try:
            crawler_ref.stop()
            _stats["status"] = "Stop requested — finishing current pages…"
            return jsonify({"ok": True, "message": "Stop signal sent."})
        except Exception as exc:
            return jsonify({"ok": False, "error": str(exc)}), 500
    return jsonify({"ok": False, "error": "No active crawl to stop."}), 400


@app.route("/api/crawl/status")
def crawl_status():
    global _is_crawling
    # Belt-and-suspenders: if workers finished but SSE didn't fire _on_crawl_finished,
    # reconcile the flag here so polling always gets the true state.
    if _is_crawling and _crawler and not _crawler.is_running:
        _on_crawl_finished()
    return jsonify(
        {
            "is_crawling": _is_crawling,
            "stats": _stats,
        }
    )


# ---------------------------------------------------------------------------
# Search endpoint
# ---------------------------------------------------------------------------


@app.route("/api/search", methods=["POST"])
def search():
    data = request.get_json(force=True)
    query = (data.get("query") or "").strip()
    if not query:
        return jsonify({"ok": False, "error": "Query is required."}), 400
    if not _search_engine:
        return jsonify({"ok": False, "error": "No index available. Start a crawl first."}), 400

    results = _search_engine.search(query)
    return jsonify({"ok": True, "results": results, "query": query})


# ---------------------------------------------------------------------------
# Index management endpoints
# ---------------------------------------------------------------------------


@app.route("/api/index/save", methods=["POST"])
def save_index():
    if not _crawler:
        return jsonify({"ok": False, "error": "No index to save — run a crawl first."}), 400
    _crawler.indexer.save()
    return jsonify({"ok": True, "message": "Index saved to data/index.json."})


@app.route("/api/data/reset", methods=["POST"])
def reset_data():
    global _search_engine
    with _state_lock:
        if _is_crawling:
            return jsonify({"ok": False, "error": "Stop the crawler before resetting."}), 409
        if _crawler:
            _crawler.indexer.clear()
        _skill_index.reset()
        _search_engine = None
        _stats.update(
            {
                "pages_crawled": 0,
                "keywords_indexed": 0,
                "status": "Ready — Data has been reset.",
                "adaptive": "",
            }
        )
    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# SkillMap endpoints
# ---------------------------------------------------------------------------


@app.route("/api/skillmap/summary")
def skillmap_summary():
    summary = _ranker.get_summary()
    return jsonify(summary)


@app.route("/api/skillmap/roles")
def skillmap_roles():
    roles = _skill_index.get_all_roles()
    return jsonify({"roles": roles})


@app.route("/api/skillmap/analyze")
def skillmap_analyze():
    role = (request.args.get("role") or "").strip()
    if not role:
        return jsonify({"ok": False, "error": "role parameter required"}), 400
    results = _ranker.rank_skills_for_role(role, top_n=20)
    count = _skill_index.get_role_job_count(role)
    payload = [{"skill": s, "pct": pct, "tier": tier} for s, pct, tier in results]
    return jsonify({"ok": True, "role": role, "count": count, "skills": payload})


@app.route("/api/skillmap/cooccurrence")
def skillmap_cooccurrence():
    from utils.config import (
        SKILLMAP_COOC_TOP_SKILLS,
        SKILLMAP_COOC_MIN_COUNT,
        SKILLMAP_COOC_MAX_PAIRS,
    )

    role = (request.args.get("role") or "").strip() or None
    pairs = _ranker.get_cooccurrence_pairs(
        role=role,
        top_skills=SKILLMAP_COOC_TOP_SKILLS,
        min_count=SKILLMAP_COOC_MIN_COUNT,
        max_pairs=SKILLMAP_COOC_MAX_PAIRS,
    )
    payload = [{"source": a, "target": b, "count": cnt} for a, b, cnt in pairs]
    return jsonify({"ok": True, "pairs": payload})


@app.route("/api/skillmap/presets")
def skillmap_presets():
    return jsonify(
        {
            "portals": SKILLMAP_SEED_URLS,
            "crawl_presets": SKILLMAP_CRAWL_PRESETS,
            "role_presets": SKILLMAP_ROLE_PRESETS,
        }
    )


# ---------------------------------------------------------------------------
# Internal helpers (mirror of app_ui.py)
# ---------------------------------------------------------------------------


def _on_crawl_finished():
    global _is_crawling
    _is_crawling = False
    pages = _crawler.pages_crawled if _crawler else 0
    keywords = _crawler.indexer.total_keywords if _crawler else 0
    _stats.update(
        {
            "pages_crawled": pages,
            "keywords_indexed": keywords,
            "status": f"Crawl complete — {pages} pages, {keywords} keywords indexed.",
            "adaptive": "",
        }
    )


def _auto_tag(message: str) -> str:
    m = message.lower()
    if "✔" in message or "✅" in message:
        return "ok"
    if "[crawling]" in m:
        return "crawl"
    if "error" in m or "✘" in m or "failed" in m or "invalid" in m:
        return "error"
    if "done" in m or "complete" in m or "─" in message:
        return "done"
    return "info"


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    # Auto-open browser after a short delay
    def open_browser():
        time.sleep(1.2)
        webbrowser.open("http://localhost:5000")

    threading.Thread(target=open_browser, daemon=True).start()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace") if hasattr(sys.stdout, "reconfigure") else None
    print("Web Crawler & Mini Search Engine")
    print("   Server running at http://localhost:5000")
    print("   Press Ctrl+C to stop.\n")
    app.run(host="0.0.0.0", port=5000, debug=False, threaded=True)
