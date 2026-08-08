"""
adaptive_controller.py
======================
Daemon thread that monitors crawler performance and adjusts parameters.
"""

import threading
import time
from utils.config import MAX_THREADS

class AdaptiveController(threading.Thread):
    """
    Monitors metrics such as queue depth and adjusts the number of active
    crawler threads up to MAX_THREADS.
    """
    def __init__(self, crawler_manager, interval=5.0):
        super().__init__(name="AdaptiveController", daemon=True)
        self.manager = crawler_manager
        self.interval = interval
        self._stop_event = threading.Event()
        
    def run(self):
        self.manager._log("[AdaptiveController] Started monitoring.")
        while not self._stop_event.is_set():
            # Wait for interval
            if self._stop_event.wait(self.interval):
                break
                
            if not self.manager._is_crawling:
                continue
                
            q_depth = self.manager._url_queue.qsize()
            active_workers = len([w for w in self.manager._workers if w.is_alive()])
            
            # Simple scaling logic
            if q_depth > active_workers * 10 and active_workers < MAX_THREADS:
                # Add a worker
                self.manager._log(f"[AdaptiveController] Queue deep ({q_depth}). Scaling up threads (current: {active_workers}).")
                self.manager.add_worker()
            elif q_depth < active_workers * 2 and active_workers > 1:
                # We could remove a worker here, but Python threads don't support
                # forced termination easily without poisoning the queue. 
                # A poison pill would be read by ANY worker, not necessarily the one we want.
                # So for now, we just log.
                pass
                
            # Log periodic stats to UI
            self.manager._log(f"[Stats] Active Threads: {active_workers} | Queue Depth: {q_depth}")

    def stop(self):
        self._stop_event.set()
