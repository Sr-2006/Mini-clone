"""
app_ui.py
=========
Tkinter GUI for the Web Crawler & Mini Search Engine.

Event Handling Concepts Demonstrated:
  - Button clicks bound to handlers (start_crawl, stop_crawl, do_search, save_index)
  - Entry widget key-press (<Return>) triggers search
  - root.after() polls the ui_queue for log messages at UI_POLL_INTERVAL_MS
  - Worker threads NEVER touch Tkinter widgets directly —
    only the main thread modifies the GUI (thread-safe UI updates).

Layout:
  ┌──────────────────────────────────────────────────┐
  │  Title banner                                    │
  ├──────────────────────────────────────────────────┤
  │  [Seed URL]  [Depth]  [Pages]  [Workers]          │
  │  [Start Crawling]  [Stop Crawling]  [Save Index] │
  ├────────────────────┬─────────────────────────────┤
  │  Crawl Log         │  Search Panel               │
  │  (scrolled text)   │  [Search Entry] [Search]    │
  │                    │  Results (Listbox)          │
  │                    │  Result Detail              │
  ├────────────────────┴─────────────────────────────┤
  │  Status bar                                      │
  └──────────────────────────────────────────────────┘
"""

import queue as stdlib_queue
import tkinter as tk
from tkinter import ttk, messagebox, font as tkfont

from crawler.crawler_manager import CrawlerManager
from search.search_engine import SearchEngine
from indexer.skill_index import SkillIndex
from search.skill_ranker import SkillRanker
from ui.skillmap_tab import SkillMapTab
from utils.config import (
    DEFAULT_MAX_DEPTH,
    DEFAULT_MAX_PAGES,
    DEFAULT_NUM_WORKERS,
    UI_POLL_INTERVAL_MS,
    MAX_LOG_LINES,
)


# ---------------------------------------------------------------------------
# Colour palette
# ---------------------------------------------------------------------------
_BG         = "#1e1e2e"   # main background
_BG2        = "#27273a"   # panel / card background
_BG3        = "#313145"   # input / text area background
_ACCENT     = "#7c3aed"   # purple accent
_ACCENT2    = "#a855f7"   # lighter purple for hover
_GREEN      = "#22c55e"   # success / start button
_GREEN2     = "#16a34a"
_RED        = "#ef4444"   # stop / error button
_RED2       = "#b91c1c"
_TEAL       = "#14b8a6"   # save button
_TEAL2      = "#0d9488"
_FG         = "#e2e8f0"   # primary text
_FG2        = "#94a3b8"   # secondary / muted text
_GOLD       = "#fbbf24"   # search result rank numbers


class AppUI:
    """
    Main application window.

    Wires together the CrawlerManager and SearchEngine with a responsive
    Tkinter GUI.  All background-thread communication is done via
    self._ui_queue and polled with root.after().
    """

    def __init__(self, root: tk.Tk) -> None:
        self._root = root
        self._ui_queue: stdlib_queue.Queue = stdlib_queue.Queue()
        self._crawler: CrawlerManager | None = None
        self._search_engine: SearchEngine | None = None
        self._is_crawling = False
        self._skill_index = SkillIndex()
        self._ranker = SkillRanker(self._skill_index)

        self._configure_root()
        self._build_styles()
        self._build_ui()
        self._poll_ui_queue()   # start the periodic update loop

    # ======================================================================
    # Root window setup
    # ======================================================================

    def _configure_root(self) -> None:
        self._root.title("🌐 Web Crawler & Mini Search Engine")
        self._root.geometry("1280x780")
        self._root.minsize(960, 640)
        self._root.configure(bg=_BG)
        self._root.resizable(True, True)

        # Try to set a window icon (silently ignore if unavailable)
        try:
            self._root.iconbitmap(default="")
        except Exception:
            pass

    def _build_styles(self) -> None:
        style = ttk.Style(self._root)
        style.theme_use("clam")

        style.configure("TFrame",       background=_BG)
        style.configure("Card.TFrame",  background=_BG2, relief="flat")
        style.configure("TLabel",       background=_BG,  foreground=_FG,
                        font=("Segoe UI", 10))
        style.configure("Title.TLabel", background=_BG,  foreground=_FG,
                        font=("Segoe UI", 22, "bold"))
        style.configure("Sub.TLabel",   background=_BG,  foreground=_FG2,
                        font=("Segoe UI", 10))
        style.configure("Status.TLabel",background=_BG,  foreground=_ACCENT2,
                        font=("Segoe UI", 10, "italic"))
        style.configure("CardTitle.TLabel", background=_BG2, foreground=_ACCENT2,
                        font=("Segoe UI", 11, "bold"))

        style.configure("TEntry",
                        fieldbackground=_BG3,
                        foreground=_FG,
                        insertcolor=_FG,
                        borderwidth=0,
                        font=("Segoe UI", 10))

        # Custom button helper stored on self (drawn manually with tk.Button)

    # ======================================================================
    # UI Construction
    # ======================================================================

    def _build_ui(self) -> None:
        # ---- Header -------------------------------------------------------
        self._build_header()

        # ---- Control panel ------------------------------------------------
        self._build_control_panel()

        # ---- Main content area (Notebook for tabs) ----------------
        self._notebook = ttk.Notebook(self._root)
        self._notebook.pack(fill=tk.BOTH, expand=True, padx=16, pady=(0, 6))
        
        content = tk.Frame(self._notebook, bg=_BG)
        self._notebook.add(content, text="Crawler & Search")
        content.columnconfigure(0, weight=3)
        content.columnconfigure(1, weight=2)
        content.rowconfigure(0, weight=1)

        self._build_log_panel(content)
        self._build_search_panel(content)

        # ── SkillMap Tab ───────────────────────────────────────────────────
        self._skillmap_tab = SkillMapTab(
            parent         = self._notebook,
            skill_index    = self._skill_index,
        )
        self._notebook.add(self._skillmap_tab.frame, text="⚡ SkillMap")

        # ---- Status bar ---------------------------------------------------
        self._build_status_bar()

    # ------------------------------------------------------------------
    # Header
    # ------------------------------------------------------------------

    def _build_header(self) -> None:
        header = tk.Frame(self._root, bg=_ACCENT, pady=12)
        header.pack(fill=tk.X)

        tk.Label(
            header,
            text="🌐  Web Crawler & Mini Search Engine",
            font=("Segoe UI", 18, "bold"),
            bg=_ACCENT, fg="white",
        ).pack(side=tk.LEFT, padx=20)

        tk.Label(
            header,
            text="Multithreaded · OOP · BFS · Inverted Index",
            font=("Segoe UI", 9),
            bg=_ACCENT, fg="#ddd6fe",
        ).pack(side=tk.LEFT, padx=4)

    # ------------------------------------------------------------------
    # Control panel
    # ------------------------------------------------------------------

    def _build_control_panel(self) -> None:
        panel = tk.Frame(self._root, bg=_BG2, pady=10, padx=16)
        panel.pack(fill=tk.X, padx=16, pady=8)

                # Row 1 - Presets
        presets_row = tk.Frame(panel, bg=_BG2)
        presets_row.pack(fill=tk.X, pady=(0, 6))

        import utils.config as cfg
        tk.Label(presets_row, text="Portal Preset:", bg=_BG2, fg=_FG, font=("Segoe UI", 9)).pack(side=tk.LEFT)
        self._portal_preset_var = tk.StringVar(value="Custom")
        portal_cb = ttk.Combobox(presets_row, textvariable=self._portal_preset_var, values=["Custom"] + list(cfg.SKILLMAP_SEED_URLS.keys()), state="readonly", width=15)
        portal_cb.pack(side=tk.LEFT, padx=(4, 16))
        portal_cb.bind("<<ComboboxSelected>>", self._on_portal_preset)

        tk.Label(presets_row, text="Scan Preset:", bg=_BG2, fg=_FG, font=("Segoe UI", 9)).pack(side=tk.LEFT)
        self._scan_preset_var = tk.StringVar(value="Custom")
        scan_cb = ttk.Combobox(presets_row, textvariable=self._scan_preset_var, values=["Custom"] + list(cfg.SKILLMAP_CRAWL_PRESETS.keys()), state="readonly", width=22)
        scan_cb.pack(side=tk.LEFT, padx=(4, 16))
        scan_cb.bind("<<ComboboxSelected>>", self._on_scan_preset)

        # Row 2 – input fields
        fields_row = tk.Frame(panel, bg=_BG2)
        fields_row.pack(fill=tk.X)

        self._seed_var  = tk.StringVar(value="https://en.wikipedia.org/wiki/Python_(programming_language)")
        self._depth_var = tk.StringVar(value=str(DEFAULT_MAX_DEPTH))
        self._pages_var = tk.StringVar(value=str(DEFAULT_MAX_PAGES))
        self._workers_var = tk.StringVar(value=str(DEFAULT_NUM_WORKERS))

        self._make_labelled_entry(fields_row, "🔗 Seed URL",    self._seed_var,  width=55)
        self._make_labelled_entry(fields_row, "📐 Max Depth",   self._depth_var, width=6)
        self._make_labelled_entry(fields_row, "📄 Max Pages",   self._pages_var, width=6)
        self._make_labelled_entry(fields_row, "⚙️ Workers",     self._workers_var, width=6)

        # Row 2 – extra options (Enhancement checkboxes)
        options_row = tk.Frame(panel, bg=_BG2)
        options_row.pack(fill=tk.X, pady=(6, 0))

        self._strict_domain_var = tk.BooleanVar(value=True)
        self._filter_low_value_var = tk.BooleanVar(value=True)

        tk.Checkbutton(
            options_row, text="Restrict to same domain",
            variable=self._strict_domain_var,
            bg=_BG2, fg=_FG, selectcolor=_BG3,
            activebackground=_BG2, activeforeground=_FG,
            font=("Segoe UI", 9), relief="flat", bd=0,
        ).pack(side=tk.LEFT, padx=(0, 16))

        tk.Checkbutton(
            options_row, text="Filter low-value pages",
            variable=self._filter_low_value_var,
            bg=_BG2, fg=_FG, selectcolor=_BG3,
            activebackground=_BG2, activeforeground=_FG,
            font=("Segoe UI", 9), relief="flat", bd=0,
        ).pack(side=tk.LEFT)

        # Row 3 – action buttons
        btn_row = tk.Frame(panel, bg=_BG2)
        btn_row.pack(fill=tk.X, pady=(10, 0))

        self._start_btn = self._make_button(
            btn_row, "▶  Start Crawling", _GREEN, _GREEN2, self._on_start_crawl,
        )
        self._stop_btn = self._make_button(
            btn_row, "⏹  Stop Crawling", _RED, _RED2, self._on_stop_crawl,
            state=tk.DISABLED,
        )
        self._reset_btn = self._make_button(
            btn_row, "🔄  Reset Data", "#475569", "#334155", self._on_reset_data,
        )
        self._save_btn = self._make_button(
            btn_row, "💾  Save Index", _TEAL, _TEAL2, self._on_save_index,
        )

    def _on_portal_preset(self, event=None) -> None:
        from utils.config import SKILLMAP_SEED_URLS
        portal = self._portal_preset_var.get()
        if portal != "Custom":
            seed = SKILLMAP_SEED_URLS.get(portal, "")
            self._seed_var.set(seed)

    def _on_scan_preset(self, event=None) -> None:
        from utils.config import SKILLMAP_CRAWL_PRESETS
        preset_name = self._scan_preset_var.get()
        if preset_name != "Custom":
            preset = SKILLMAP_CRAWL_PRESETS.get(preset_name, {})
            if preset:
                self._depth_var.set(str(preset.get("max_depth", 2)))
                self._pages_var.set(str(preset.get("max_pages", 150)))
                self._workers_var.set(str(preset.get("num_workers", 4)))

    def _make_labelled_entry(self, parent, label_text, var, width=20):
        frame = tk.Frame(parent, bg=_BG2)
        frame.pack(side=tk.LEFT, padx=(0, 12))
        tk.Label(frame, text=label_text, bg=_BG2, fg=_FG2,
                 font=("Segoe UI", 9)).pack(anchor="w")
        entry = tk.Entry(
            frame, textvariable=var, width=width,
            bg=_BG3, fg=_FG, insertbackground=_FG,
            relief="flat", font=("Segoe UI", 10),
            bd=4,
        )
        entry.pack()
        return entry

    def _make_button(self, parent, text, color, hover_color, command, state=tk.NORMAL):
        btn = tk.Button(
            parent,
            text=text,
            bg=color, fg="white", activebackground=hover_color,
            activeforeground="white",
            relief="flat",
            font=("Segoe UI", 10, "bold"),
            padx=14, pady=6,
            bd=0, cursor="hand2",
            command=command,
            state=state,
        )
        btn.pack(side=tk.LEFT, padx=(0, 8))

        # Hover effect
        btn.bind("<Enter>", lambda e: btn.configure(bg=hover_color))
        btn.bind("<Leave>", lambda e: btn.configure(bg=color if btn["state"] == tk.NORMAL else color))
        return btn

    # ------------------------------------------------------------------
    # Crawl log panel
    # ------------------------------------------------------------------

    def _build_log_panel(self, parent) -> None:
        frame = tk.Frame(parent, bg=_BG2, bd=0)
        frame.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        frame.rowconfigure(1, weight=1)
        frame.columnconfigure(0, weight=1)

        tk.Label(frame, text="📋  Crawl Log", bg=_BG2, fg=_ACCENT2,
                 font=("Segoe UI", 11, "bold")).grid(row=0, column=0, sticky="w", padx=10, pady=(8, 4))

        self._log_text = tk.Text(
            frame,
            bg=_BG3, fg=_FG,
            font=("Consolas", 9),
            relief="flat", bd=0,
            state=tk.DISABLED,
            wrap=tk.WORD,
            padx=8, pady=6,
            selectbackground=_ACCENT,
        )
        self._log_text.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 8))

        scrollbar = ttk.Scrollbar(frame, command=self._log_text.yview)
        scrollbar.grid(row=1, column=1, sticky="ns", pady=(0, 8))
        self._log_text.configure(yscrollcommand=scrollbar.set)

        # Tag colours for different log levels
        self._log_text.tag_configure("ok",    foreground=_GREEN)
        self._log_text.tag_configure("crawl", foreground="#93c5fd")
        self._log_text.tag_configure("error", foreground=_RED)
        self._log_text.tag_configure("info",  foreground=_FG2)
        self._log_text.tag_configure("done",  foreground=_GOLD, font=("Consolas", 9, "bold"))

    # ------------------------------------------------------------------
    # Search panel
    # ------------------------------------------------------------------

    def _build_search_panel(self, parent) -> None:
        frame = tk.Frame(parent, bg=_BG2, bd=0)
        frame.grid(row=0, column=1, sticky="nsew")
        frame.rowconfigure(2, weight=2)
        frame.rowconfigure(4, weight=1)
        frame.columnconfigure(0, weight=1)

        tk.Label(frame, text="🔍  Search Engine", bg=_BG2, fg=_ACCENT2,
                 font=("Segoe UI", 11, "bold")).grid(row=0, column=0, columnspan=2,
                                                      sticky="w", padx=10, pady=(8, 4))

        # Search input row
        search_row = tk.Frame(frame, bg=_BG2)
        search_row.grid(row=1, column=0, columnspan=2, sticky="ew", padx=8, pady=(0, 6))
        search_row.columnconfigure(0, weight=1)

        self._search_var = tk.StringVar()
        self._search_entry = tk.Entry(
            search_row,
            textvariable=self._search_var,
            bg=_BG3, fg=_FG, insertbackground=_FG,
            relief="flat", font=("Segoe UI", 11),
            bd=4,
        )
        self._search_entry.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self._search_entry.bind("<Return>", lambda _: self._on_search())

        tk.Button(
            search_row,
            text="Search",
            bg=_ACCENT, fg="white", activebackground=_ACCENT2,
            activeforeground="white",
            relief="flat", font=("Segoe UI", 10, "bold"),
            padx=12, pady=5, bd=0, cursor="hand2",
            command=self._on_search,
        ).grid(row=0, column=1)

        # Result count label
        self._result_count_var = tk.StringVar(value="No search yet.")
        tk.Label(frame, textvariable=self._result_count_var, bg=_BG2, fg=_FG2,
                 font=("Segoe UI", 9, "italic")).grid(
            row=2, column=0, columnspan=2, sticky="w", padx=10, pady=(0, 2))

        # Results listbox
        self._results_listbox = tk.Listbox(
            frame,
            bg=_BG3, fg=_FG, selectbackground=_ACCENT,
            relief="flat", font=("Segoe UI", 9),
            bd=0, activestyle="none",
            highlightthickness=0,
        )
        self._results_listbox.grid(row=3, column=0, sticky="nsew", padx=8, pady=(0, 4))
        self._results_listbox.bind("<<ListboxSelect>>", self._on_result_selected)
        frame.rowconfigure(3, weight=3)

        lb_scroll = ttk.Scrollbar(frame, command=self._results_listbox.yview)
        lb_scroll.grid(row=3, column=1, sticky="ns", pady=(0, 4))
        self._results_listbox.configure(yscrollcommand=lb_scroll.set)

        # Detail text (shows selected URL)
        tk.Label(frame, text="Selected URL:", bg=_BG2, fg=_FG2,
                 font=("Segoe UI", 9)).grid(row=4, column=0, columnspan=2,
                                             sticky="w", padx=10, pady=(4, 0))
        self._url_detail = tk.Text(
            frame,
            bg=_BG3, fg=_GOLD,
            font=("Consolas", 9),
            height=3, relief="flat", bd=0,
            wrap=tk.WORD, padx=6, pady=4,
            state=tk.DISABLED,
        )
        self._url_detail.grid(row=5, column=0, columnspan=2, sticky="ew", padx=8, pady=(0, 8))

    # ------------------------------------------------------------------
    # Status bar
    # ------------------------------------------------------------------

    def _build_status_bar(self) -> None:
        bar = tk.Frame(self._root, bg=_BG2, pady=4)
        bar.pack(fill=tk.X, side=tk.BOTTOM)

        self._status_var = tk.StringVar(value="Ready — Enter a seed URL and click Start Crawling.")
        tk.Label(bar, textvariable=self._status_var, bg=_BG2, fg=_ACCENT2,
                 font=("Segoe UI", 9, "italic"), anchor="w").pack(side=tk.LEFT, padx=12)

        self._pages_count_var = tk.StringVar(value="Pages crawled: 0 | Keywords indexed: 0")
        tk.Label(bar, textvariable=self._pages_count_var, bg=_BG2, fg=_FG2,
                 font=("Segoe UI", 9)).pack(side=tk.RIGHT, padx=12)
                 
        self._adaptive_stats_var = tk.StringVar(value="")
        tk.Label(bar, textvariable=self._adaptive_stats_var, bg=_BG2, fg="#3b82f6",
                 font=("Segoe UI", 9, "bold")).pack(side=tk.RIGHT, padx=12)

    # ======================================================================
    # Event handlers
    # ======================================================================



    def _on_reset_data(self) -> None:
        """Clear all search indexes, skill maps, and UI state."""
        import tkinter.messagebox as messagebox
        if self._is_crawling:
            messagebox.showwarning("Crawler Running", "Please stop the crawler before resetting data.")
            return
            
        if messagebox.askyesno("Reset Data", "Are you sure you want to clear all indexed data and logs?"):
            self._indexer.clear()
            if self._skill_index:
                self._skill_index.reset()
                
            self._clear_log()
            self._results_listbox.delete(0, tk.END)
            self._result_count_var.set("No search yet.")
            self._pages_count_var.set("Pages crawled: 0 | Keywords indexed: 0")
            self._adaptive_stats_var.set("")
            self._status_var.set("Ready — Data has been reset.")
            
            if hasattr(self, "_skillmap_tab"):
                self._skillmap_tab.clear_view()

    def _on_start_crawl(self) -> None:
        """Start Crawling button handler."""
        seed_url = self._seed_var.get().strip()
        if not seed_url:
            messagebox.showwarning("Input Required", "Please enter a seed URL.")
            return

        try:
            max_depth = int(self._depth_var.get())
            max_pages = int(self._pages_var.get())
            num_workers = int(self._workers_var.get())
        except ValueError:
            messagebox.showerror("Invalid Input", "Depth, Pages, and Workers must be integers.")
            return

        if max_depth < 1 or max_pages < 1 or num_workers < 1:
            messagebox.showerror("Invalid Input", "Depth, Pages, and Workers must be ≥ 1.")
            return

        # Clear the log
        self._clear_log()
        self._results_listbox.delete(0, tk.END)
        self._result_count_var.set("No search yet.")

        # Create a fresh CrawlerManager with a NEW ui_queue
        self._ui_queue = stdlib_queue.Queue()
        self._crawler = CrawlerManager(self._ui_queue, num_workers=num_workers, skill_index=self._skill_index)

        # Start crawling in background threads
        started = self._crawler.start(
            seed_url,
            max_depth,
            max_pages,
            strict_domain=self._strict_domain_var.get(),
            filter_irrelevant=self._filter_low_value_var.get(),
            use_selenium=False,
            reset_skill_index=False
        )
        if not started:
            return

        # Wire up the search engine to this crawl's indexer
        self._search_engine = SearchEngine(self._crawler.indexer)

        # Update UI state
        self._is_crawling = True
        self._start_btn.configure(state=tk.DISABLED)
        self._stop_btn.configure(state=tk.NORMAL)
        self._status_var.set(f"Crawling… seed: {seed_url}")

    def _on_stop_crawl(self) -> None:
        """Stop Crawling button handler."""
        if self._crawler:
            self._crawler.stop()
        self._status_var.set("Stop requested — finishing current pages…")

    def _on_search(self) -> None:
        """Search button handler."""
        query = self._search_var.get().strip()
        if not query:
            messagebox.showinfo("Search", "Please enter a keyword to search.")
            return

        if not self._search_engine:
            messagebox.showinfo(
                "No Index",
                "No index available. Start a crawl first (or load a saved index).",
            )
            return

        results = self._search_engine.search(query)
        self._results_listbox.delete(0, tk.END)

        if not results:
            self._result_count_var.set(f'No results for "{query}".')
            return

        self._result_count_var.set(f'{len(results)} result(s) for "{query}"')
        for item in results:
            display = f"[{item['score']:>3}]  {item['url']}"
            self._results_listbox.insert(tk.END, display)

        # Auto-select first result
        self._results_listbox.selection_set(0)
        self._show_result_detail(results[0]["url"])

        # Store raw results for detail lookup
        self._search_results = results

    def _on_result_selected(self, event) -> None:
        """Listbox selection handler — show the full URL in the detail box."""
        selection = self._results_listbox.curselection()
        if not selection or not hasattr(self, "_search_results"):
            return
        idx = selection[0]
        if idx < len(self._search_results):
            self._show_result_detail(self._search_results[idx]["url"])

    def _on_save_index(self) -> None:
        """Save index button handler."""
        if not self._crawler:
            messagebox.showinfo("Save Index", "No index to save — run a crawl first.")
            return
        self._crawler.indexer.save()
        messagebox.showinfo("Saved", "Index saved to data/index.json successfully.")

    # ======================================================================
    # Thread-safe UI update loop (root.after polling)
    # ======================================================================

    def _poll_ui_queue(self) -> None:
        """
        Called periodically by root.after().

        Drains the ui_queue and appends all pending log messages to the
        text widget.  This is the ONLY safe way for background threads to
        update the Tkinter GUI.
        """
        try:
            while True:
                msg = self._ui_queue.get_nowait()

                if msg == "CRAWL_DONE":
                    self._on_crawl_finished()
                elif msg.startswith("[Stats]"):
                    self._adaptive_stats_var.set(msg)
                else:
                    self._append_log(msg)
        except stdlib_queue.Empty:
            pass

        # Schedule the next poll
        self._root.after(UI_POLL_INTERVAL_MS, self._poll_ui_queue)

    def _on_crawl_finished(self) -> None:
        """Called when CrawlerManager signals all workers have stopped."""
        self._is_crawling = False
        self._start_btn.configure(state=tk.NORMAL)
        self._stop_btn.configure(state=tk.DISABLED)
        self._adaptive_stats_var.set("")

        pages = self._crawler.pages_crawled if self._crawler else 0
        keywords = self._crawler.indexer.total_keywords if self._crawler else 0
        self._status_var.set(f"Crawl complete — {pages} pages, {keywords} keywords indexed.")
        self._pages_count_var.set(f"Pages crawled: {pages} | Keywords indexed: {keywords}")
        self._append_log(
            f"\n{'─'*60}\n✅  Crawl complete — {pages} page(s) indexed, "
            f"{keywords} unique keyword(s).\n{'─'*60}\n",
            tag="done",
        )

    # ======================================================================
    # Log helpers
    # ======================================================================

    def _append_log(self, message: str, tag: str = None) -> None:
        """Append *message* to the crawl log text area."""
        if tag is None:
            tag = self._auto_tag(message)

        self._log_text.configure(state=tk.NORMAL)
        self._log_text.insert(tk.END, message + "\n", tag)

        # Trim old lines to avoid unbounded memory growth
        line_count = int(self._log_text.index(tk.END).split(".")[0])
        if line_count > MAX_LOG_LINES:
            self._log_text.delete("1.0", f"{line_count - MAX_LOG_LINES}.0")

        self._log_text.see(tk.END)
        self._log_text.configure(state=tk.DISABLED)

        # Update status bar page count live if crawling
        if self._is_crawling and self._crawler:
            pages = self._crawler.pages_crawled
            keywords = self._crawler.indexer.total_keywords
            self._pages_count_var.set(f"Pages crawled: {pages} | Keywords indexed: {keywords}")

    def _auto_tag(self, message: str) -> str:
        """Heuristically assign a colour tag based on message content."""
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

    def _clear_log(self) -> None:
        self._log_text.configure(state=tk.NORMAL)
        self._log_text.delete("1.0", tk.END)
        self._log_text.configure(state=tk.DISABLED)

    # ======================================================================
    # Search result detail
    # ======================================================================

    def _show_result_detail(self, url: str) -> None:
        self._url_detail.configure(state=tk.NORMAL)
        self._url_detail.delete("1.0", tk.END)
        self._url_detail.insert(tk.END, url)
        self._url_detail.configure(state=tk.DISABLED)
