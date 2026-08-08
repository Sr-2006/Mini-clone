"""
crawler_manager.py
==================
Orchestrates the entire crawl lifecycle.

Responsibilities:
  - Validates and seeds the URL queue with the user's seed URL.
  - Creates and starts N worker threads.
  - Broadcasts the stop signal when the user clicks "Stop" or limits are reached.
  - Sends a "DONE" sentinel to the UI queue so the GUI knows crawling finished.
"""

import threading
import queue as stdlib_queue

from crawler.url_queue import URLQueue
from crawler.worker import CrawlerWorker
from indexer.indexer import Indexer
from utils.helpers import is_valid_url
from crawler.adaptive_controller import AdaptiveController
from utils.config import DEFAULT_NUM_WORKERS

# -- SkillMap addition ------------------------------------------------------
from indexer.skill_index import SkillIndex
# --------------------------------------------------------------------------



class CrawlerManager:
    """
    Manages the pool of CrawlerWorker threads and shared state.

    Shared state (all protected by locks or thread-safe containers):
      - url_queue   : URLQueue  – BFS frontier
      - visited     : set       – already-seen URLs (guarded by visited_lock)
      - indexer     : Indexer   – inverted index (internally thread-safe)
      - page_count  : list[int] – mutable counter shared via page_count_lock
      - stop_event  : Event     – signals workers to exit

    Parameters
    ----------
    ui_queue : queue.Queue
        Channel for sending log strings to the GUI thread.
    num_workers : int, optional
        Number of concurrent worker threads (default: DEFAULT_NUM_WORKERS).
    """

    def __init__(
        self, ui_queue: stdlib_queue.Queue, num_workers: int = DEFAULT_NUM_WORKERS, skill_index=None
    ) -> None:
        self._ui_queue = ui_queue
        self._num_workers = max(1, min(num_workers, 10))  # clamp 1–10

        # Shared state
        self._url_queue = URLQueue()
        self._visited: set = set()
        self._visited_lock = threading.Lock()
        self._indexer = Indexer()
        self._page_count = [0]                  # mutable list acting as counter
        self._page_count_lock = threading.Lock()
        self._stop_event = threading.Event()

        self._workers: list[CrawlerWorker] = []
        self._adaptive_controller: AdaptiveController | None = None
        self._skill_index = skill_index

        self._max_depth = 0
        self._max_pages = 0
        self._is_crawling = False
        self._use_selenium = False
        self._monitor_thread: threading.Thread | None = None

        # Enhancement settings
        self._seed_domain = ""
        self._strict_domain = True
        self._filter_irrelevant = True

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def start(
        self,
        seed_url: str,
        max_depth: int,
        max_pages: int,
        strict_domain: bool = True,
        filter_irrelevant: bool = True,
        use_selenium: bool = False,
        reset_skill_index: bool = False
    ) -> bool:
        """
        Validate inputs, reset state, seed the queue, and launch workers.

        Returns True if crawling started successfully, False on invalid input.
        """
        if not is_valid_url(seed_url):
            self._ui_queue.put(f"[ERROR] Invalid seed URL: {seed_url}")
            return False

        from utils.helpers import get_domain
        self._seed_domain = get_domain(seed_url)
        self._strict_domain = strict_domain
        self._filter_irrelevant = filter_irrelevant

        # Reset shared state for a fresh crawl
        self._reset(max_pages)

        # Seed the BFS queue
        self._url_queue.put(seed_url, depth=0)

        if reset_skill_index and self._skill_index is not None:
            self._skill_index.reset()

        self._max_depth = max_depth
        self._max_pages = max_pages
        self._use_selenium = use_selenium

        # Spawn worker threads
        for _ in range(self._num_workers):
            self.add_worker()

        # Launch adaptive controller
        self._is_crawling = True
        self._adaptive_controller = AdaptiveController(self)
        self._adaptive_controller.start()

        self._ui_queue.put(
            f"[CrawlerManager] Started {self._num_workers} workers. "
            f"Seed: {seed_url}  Max depth: {max_depth}  Max pages: {max_pages}"
        )

        # Launch a daemon monitor thread that waits for all workers to finish
        # and then sends the DONE signal to the UI queue.
        self._monitor_thread = threading.Thread(
            target=self._monitor_workers, daemon=True, name="CrawlMonitor"
        )
        self._monitor_thread.start()

        return True

    def stop(self) -> None:
        """Signal all workers to stop and wait for them."""
        self._stop_event.set()
        if self._adaptive_controller:
            self._adaptive_controller.stop()
        for _ in self._workers:
            self._url_queue.put_sentinel()
        self._ui_queue.put("[CrawlerManager] Stop requested — workers shutting down…")

    @property
    def indexer(self) -> "Indexer":
        """Expose the shared index so the search engine can query it."""
        return self._indexer

    @property
    def pages_crawled(self) -> int:
        """Return the number of pages crawled so far."""
        with self._page_count_lock:
            return self._page_count[0]

    @property
    def is_running(self) -> bool:
        """Return True if any worker thread is still alive."""
        return any(w.is_alive() for w in self._workers)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def add_worker(self):
        worker = CrawlerWorker(
            worker_id=len(self._workers) + 1,
            url_queue=self._url_queue,
            visited=self._visited,
            visited_lock=self._visited_lock,
            indexer=self._indexer,
            ui_queue=self._ui_queue,
            stop_event=self._stop_event,
            max_depth=self._max_depth,
            max_pages=self._max_pages,
            page_count=self._page_count,
            page_count_lock=self._page_count_lock,
            seed_domain=self._seed_domain,
            strict_domain=self._strict_domain,
            filter_irrelevant=self._filter_irrelevant,
            skill_index=self._skill_index
        )
        worker.start()
        self._workers.append(worker)

    def _reset(self, max_pages: int) -> None:
        """Reset all shared mutable state before a new crawl."""
        self._stop_event.clear()
        self._url_queue.clear()
        self._visited.clear()
        self._indexer.clear()
        self._page_count[0] = 0
        self._workers.clear()

    def _monitor_workers(self) -> None:
        """
        Wait for all workers to complete, then notify the GUI.

        Runs in its own daemon thread so it never blocks the GUI event loop.
        """
        for worker in self._workers:
            worker.join()

        if self._skill_index is not None:
            try:
                self._skill_index.save()
            except Exception as e:
                self._ui_queue.put(f"[SkillMap] Failed to save skill index: {e}")

        self._is_crawling = False
        self._ui_queue.put("__CRAWL_DONE__")   # special token read by the GUI


    def _log(self, message: str) -> None:
        self._ui_queue.put(message)

