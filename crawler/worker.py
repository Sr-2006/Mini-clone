"""
worker.py
=========
Worker thread class – the heart of the multithreaded crawl engine.

Multithreading Concept:
  - Each CrawlerWorker is a daemon threading.Thread.
  - Workers share a URLQueue, a visited set, and an Indexer — all protected
    by threading.Lock for thread-safe mutation.
  - Workers communicate log messages back to the GUI via a ui_queue (queue.Queue).
  - A stop_event (threading.Event) lets the manager signal graceful shutdown.
"""

import threading
import requests
from requests.exceptions import RequestException

from crawler.url_queue import URLQueue
from parser.html_parser import HTMLParser
from parser.link_extractor import LinkExtractor
from parser.keyword_extractor import KeywordExtractor
from models.html_page import HTMLPage
from utils.config import REQUEST_TIMEOUT, USER_AGENT
from utils.selenium_fetcher import SeleniumFetcher, SELENIUM_AVAILABLE
from parser.semantic_analyzer import SemanticAnalyzer
from utils.priority_scorer import PriorityScorer
from utils.noise_filter import NoiseFilter
from utils.context_filter import ContextFilter

# ── SkillMap additions ─────────────────────────────────────────────────────
from crawler.job_detector import JobDetector
from indexer.skill_index import SkillIndex
from models.job_posting import JobPosting
from parser.skill_extractor import SkillExtractor
# ──────────────────────────────────────────────────────────────────────────


class CrawlerWorker(threading.Thread):
    """
    Worker thread that continuously fetches and processes URLs.

    Each worker:
      1. Dequeues (url, depth) from *url_queue*.
      2. Checks the visited set (with lock) – skips if already visited.
      3. Fetches the page via requests.Session().
      4. Parses HTML → title, text, links, keywords.
      5. Updates the inverted index (with lock).
      6. Enqueues discovered links (if within depth / page limits).
      7. Sends log messages to the GUI via *ui_queue*.
      8. Exits cleanly when a sentinel or stop_event is detected.

    Parameters
    ----------
    worker_id : int
        Unique numeric identifier (for log messages).
    url_queue : URLQueue
        Shared BFS frontier queue.
    visited : set
        Shared set of already-crawled URLs.
    visited_lock : threading.Lock
        Protects read-write access to *visited*.
    indexer : Indexer
        Shared inverted-index object (thread-safe internally).
    ui_queue : queue.Queue
        One-way channel to send log strings to the GUI thread.
    stop_event : threading.Event
        Set by the manager to request graceful shutdown.
    max_depth : int
        URLs deeper than this value are not enqueued.
    max_pages : int
        Stop crawling after this many pages have been visited.
    page_count : list[int]
        Mutable single-element list used as a shared atomic counter
        (avoids a separate Lock just for counting).
    page_count_lock : threading.Lock
        Protects read-write access to *page_count*.
    """

    def __init__(
        self,
        worker_id: int,
        url_queue: URLQueue,
        visited: set,
        visited_lock: threading.Lock,
        indexer,
        ui_queue,
        stop_event: threading.Event,
        max_depth: int,
        max_pages: int,
        page_count: list,
        page_count_lock: threading.Lock,
        seed_domain: str = "",
        strict_domain: bool = True,
        filter_irrelevant: bool = True,
        # ── SkillMap additions ─────────────────────────────────
        skill_index: SkillIndex | None = None,
        # ──────────────────────────────────────────────────────
    ) -> None:
        # daemon=True ensures threads die when the main process exits
        super().__init__(name=f"Worker-{worker_id}", daemon=True)

        self._id = worker_id
        self._url_queue = url_queue
        self._visited = visited
        self._visited_lock = visited_lock
        self._indexer = indexer

        # ── SkillMap components ────────────────────────────────
        self._skill_index   = skill_index
        self._job_detector  = JobDetector()
        self._skill_extractor = SkillExtractor()
        # ──────────────────────────────────────────────────────

        self._ui_queue = ui_queue
        self._stop_event = stop_event
        self._max_depth = max_depth
        self._max_pages = max_pages
        self._page_count = page_count          # mutable list: [count]
        self._page_count_lock = page_count_lock

        # Enhancement overrides
        self._seed_domain = seed_domain
        self._strict_domain = strict_domain
        self._filter_irrelevant = filter_irrelevant

        # Per-thread HTTP session (connection reuse → faster)
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": USER_AGENT})

        # Parser instances (stateless — safe to reuse across loop iterations)
        self._html_parser = HTMLParser()
        self._link_extractor = LinkExtractor()
        self._keyword_extractor = KeywordExtractor()
        self._semantic_analyzer = SemanticAnalyzer()

        # Filters
        self._noise_filter = NoiseFilter()
        self._context_filter = ContextFilter(indexer)
        self._priority_scorer = PriorityScorer()

        # Optional Selenium fetcher (stateful, closed on exit)
        self._selenium_fetcher = None
        if SELENIUM_AVAILABLE:
            self._selenium_fetcher = SeleniumFetcher(timeout=15)

    # ------------------------------------------------------------------
    # Thread entry point
    # ------------------------------------------------------------------

    def run(self) -> None:
        """Main worker loop – runs until sentinel or stop_event received."""
        self._log(f"[Worker-{self._id}] started.")

        try:
            while not self._stop_event.is_set():
                item = self._url_queue.get()

                # Check for poison-pill sentinel
                if URLQueue.is_sentinel(item):
                    self._url_queue.task_done()
                    self._log(f"[Worker-{self._id}] received stop signal. Exiting.")
                    break

                url, depth = item

                try:
                    self._process(url, depth)
                except Exception as exc:
                    self._log(f"[Worker-{self._id}] Unexpected error on {url}: {exc}")
                finally:
                    self._url_queue.task_done()
        finally:
            self._session.close()
            if self._selenium_fetcher:
                self._selenium_fetcher.close()

    # ------------------------------------------------------------------
    # Core processing logic
    # ------------------------------------------------------------------

    def _process(self, url: str, depth: int) -> None:
        """Fetch, parse, index a single URL and enqueue its child links."""

        # ---- (1) Domain Restriction Check -----------------------------------
        if self._strict_domain and self._seed_domain:
            from utils.helpers import get_domain
            current_domain = get_domain(url)
            if current_domain != self._seed_domain:
                # self._log(f"  ⚠ Skipped (External Domain): {url}")
                return

        # ---- (2) Irrelevant Pattern Filtering -------------------------------
        if self._filter_irrelevant:
            from utils.config import IRRELEVANT_PATTERNS
            from utils.helpers import should_filter_url
            if should_filter_url(url, IRRELEVANT_PATTERNS):
                self._log(f"  ⚠ Skipped (Irrelevant Pattern): {url}")
                return

        # ---- Guard: check global page limit ---------------------------------
        with self._page_count_lock:
            if self._page_count[0] >= self._max_pages:
                return

        # ---- Guard: mark as visited (thread-safe) ---------------------------
        with self._visited_lock:
            if url in self._visited:
                return
            self._visited.add(url)

        # ---- Fetch page -----------------------------------------------------
        self._log(f"[Crawling] {url}  (depth={depth})")
        html_content = self._fetch(url)
        if html_content is None:
            return      # error already logged inside _fetch

        # ---- Increment page counter -----------------------------------------
        with self._page_count_lock:
            self._page_count[0] += 1
            count = self._page_count[0]

        # ---- Parse HTML → title + text --------------------------------------
        parsed = self._html_parser.parse(html_content)
        title = parsed["title"]
        text = parsed["text"]

        # ---- (3) Content Relevance Filtering -------------------------------
        from utils.config import MIN_CONTENT_WORDS
        word_count = len(text.split())
        if word_count < MIN_CONTENT_WORDS:
            self._log(f"  ⚠ Skipped (Low Relevance): {url} ({word_count} words)")
            return

        # ---- Extract links --------------------------------------------------
        links = self._link_extractor.parse({"html": html_content, "base_url": url})

        # ---- Extract keywords -----------------------------------------------
        keywords, key_references = self._keyword_extractor.parse(text, indexer=self._indexer)

        # ---- Extract semantic metadata --------------------------------------
        semantic_meta = self._semantic_analyzer.parse(text)

        # ---- Build HTMLPage model ------------------------------------------
        # We only pass the extracted strings to HTMLPage, not the full dicts.
        link_urls = [lk["url"] for lk in links]

        page = HTMLPage(
            url=url,
            title=title,
            text=text,
            links=link_urls,
            depth=depth,
            keywords=keywords,
            key_references=key_references,
            semantic_meta=semantic_meta,
        )

        # ---- Update inverted index (thread-safe) ----------------------------
        self._indexer.index_page(page)

        # ── SkillMap: detect and process job pages ─────────────
        if self._skill_index is not None:
            self._handle_job_page(url, title, text)

        # Log progress to GUI
        self._log(
            f"  ✔ [{count}/{self._max_pages}] {title[:60]}  ({len(links)} links, "
            f"{len(keywords)} keywords)"
        )

        # ---- Enqueue child links (BFS) --------------------------------------
        if depth < self._max_depth:
            with self._page_count_lock:
                pages_left = self._max_pages - self._page_count[0]

            added = 0
            for link in links:
                l_url = link["url"]
                l_anchor = link.get("anchor_text", "")
                l_context = link.get("context", "")

                with self._visited_lock:
                    already_visited = l_url in self._visited
                if not already_visited and added < pages_left:
                    # Feature 4: Priority Scoring
                    score = self._priority_scorer.score(l_url, l_anchor, l_context, depth + 1)
                    self._url_queue.put(l_url, depth + 1, priority=score)
                    added += 1

    # ─── SkillMap: job page handler ───────────────────────────────

    def _handle_job_page(self, url: str, title: str, text: str) -> None:
        """
        If this page is a job posting, extract skills and update SkillIndex.
        Runs after normal indexing — completely non-blocking for the crawl.
        """
        if not self._job_detector.is_job_page(url, title, text):
            return

        portal   = self._job_detector.get_portal(url)
        role     = self._skill_extractor.extract_role(title)
        skills   = self._skill_extractor.parse(text)
        company  = self._job_detector.extract_company(text, title)
        location = self._job_detector.extract_location(text)

        if not skills:
            return

        # Persist in SkillIndex
        self._skill_index.add_job(url=url, role=role, skills=skills)

        # Build a typed JobPosting (useful for future features)
        _ = JobPosting(
            url=url, title=title, text=text, links=[], depth=0,
            keywords=skills,
            role=role, skills=skills,
            company=company, location=location, portal=portal,
        )

        self._log(
            f"  ✦ JOB [{portal}] {role} | "
            f"{len(skills)} skills: {', '.join(skills[:5])}"
            f"{'…' if len(skills) > 5 else ''}"
        )

    # ------------------------------------------------------------------
    # HTTP fetch helper
    # ------------------------------------------------------------------

    def _fetch(self, url: str) -> str | None:
        """
        Fetch *url* and return the raw HTML text, or None on failure.

        Falls back to Selenium for dynamic content (e.g. YouTube) if enabled.
        """
        try:
            response = self._session.get(url, timeout=REQUEST_TIMEOUT, allow_redirects=True)
            response.raise_for_status()

            # Only process HTML responses
            content_type = response.headers.get("Content-Type", "")
            if "text/html" not in content_type:
                return None

            html = response.text

            # ---- Selenium Fallback Logic ------------------------------------
            # If the site is dynamic (like YouTube) or the content is suspiciously
            # short, try rendering with Selenium to get the actual text.
            is_dynamic_site = "youtube.com" in url or "twitter.com" in url or "x.com" in url
            is_empty_content = len(html) < 2000  # Threshold for "suspiciously short" HTML

            if (is_dynamic_site or is_empty_content) and self._selenium_fetcher:
                self._log(f"  ✨ Rendering dynamic content for {url}...")
                dynamic_html = self._selenium_fetcher.fetch(url)
                if dynamic_html:
                    return dynamic_html

            return html

        except RequestException as exc:
            # Final fallback: if requests failed but it's a dynamic site, try Selenium
            if self._selenium_fetcher and ("youtube.com" in url or "x.com" in url):
                self._log(f"  ✨ Requests failed, retrying {url} with Selenium...")
                return self._selenium_fetcher.fetch(url)

            self._log(f"  ✘ Error fetching {url}: {exc}")
            return None

    # ------------------------------------------------------------------
    # UI communication helper
    # ------------------------------------------------------------------

    def _log(self, message: str) -> None:
        """Send a log message to the GUI via the thread-safe ui_queue."""
        self._ui_queue.put(message)
