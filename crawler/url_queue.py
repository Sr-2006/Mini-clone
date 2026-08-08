"""
url_queue.py
============
Thread-safe URL queue wrapper for the BFS crawl frontier.

Wraps queue.Queue so worker threads can safely get / put (URL, depth) tuples
without manual locking.  The sentinel value (None, None) signals workers to stop.
"""

import queue
from utils.helpers import is_valid_url


class URLQueue:
    """
    Thread-safe Breadth-First-Search frontier queue.

    Internally holds (url: str, depth: int) tuples.
    Wraps Python's stdlib queue.Queue which is inherently thread-safe.

    Usage
    -----
    q = URLQueue()
    q.put(seed_url, depth=0)
    url, depth = q.get()          # blocks until item available
    q.task_done()                  # signal item processed (for join())
    q.put_sentinel()               # signal worker to exit
    """

    _SENTINEL = (float('-inf'), None, None)       # poison pill to terminate workers

    @classmethod
    def is_sentinel(cls, item) -> bool:
        """Check if an item dequeued from get() is the stop sentinel."""
        return item == (None, None)

    def __init__(self) -> None:
        self._queue: queue.PriorityQueue = queue.PriorityQueue()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def put(self, url: str, depth: int, priority: float = 0.0) -> None:
        """
        Enqueue *(priority, depth, url)* tuple if the URL appears valid.

        Silently ignores invalid URLs to keep callers simple.
        """
        if url and is_valid_url(url):
            self._queue.put((priority, depth, url))

    def get(self):
        """
        Dequeue and return the next *(url, depth)* tuple.

        Blocks indefinitely until an item is available.
        Returns *(None, None)* when a stop sentinel is dequeued.
        """
        item = self._queue.get()
        if item == self._SENTINEL:
            return None, None
            
        priority, depth, url = item
        return url, depth

    def task_done(self) -> None:
        """Mark the most recently dequeued item as processed."""
        self._queue.task_done()

    def put_sentinel(self) -> None:
        """Enqueue a poison-pill to signal a worker thread to exit."""
        self._queue.put(self._SENTINEL)

    def empty(self) -> bool:
        """Return True if the queue currently has no items."""
        return self._queue.empty()

    def qsize(self) -> int:
        """Return the approximate number of items in the queue."""
        return self._queue.qsize()

    def clear(self) -> None:
        """
        Drain the queue.

        Called when crawling is stopped early to prevent workers from
        picking up leftover items on the next crawl session.
        """
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
                self._queue.task_done()
            except queue.Empty:
                break

    @staticmethod
    def is_sentinel(item: tuple) -> bool:
        """Return True if *item* is the stop sentinel. 
           (Note: worker.py gets (url, depth), so we check if both are None).
        """
        return item == (None, None)
