"""
main.py
=======
Application entry point for the Web Crawler & Mini Search Engine.

Run with:
    python main.py

This module:
  1. Adjusts sys.path so all sub-packages (crawler/, parser/, …) resolve correctly
     regardless of the working directory.
  2. Creates the Tkinter root window.
  3. Instantiates AppUI which wires together the entire application.
  4. Starts the Tkinter event loop (mainloop).
"""

import sys
import os
import tkinter as tk

# ---------------------------------------------------------------------------
# Ensure the project root is on sys.path so relative imports work when the
# script is double-clicked or run via `python main.py` from any directory.
# ---------------------------------------------------------------------------
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from ui.app_ui import AppUI   # noqa: E402  (import after path fix)


def main() -> None:
    """Create the Tkinter root, start AppUI, and enter the event loop."""
    root = tk.Tk()

    # High-DPI awareness on Windows (Python 3.8+)
    try:
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass  # Not on Windows, or ctypes unavailable — safe to ignore

    app = AppUI(root)   # noqa: F841 — kept alive by root's event loop

    # Graceful close: stop any running crawl before destroying the window
    def on_close():
        if app._crawler and app._is_crawling:
            app._crawler.stop()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()


if __name__ == "__main__":
    main()
