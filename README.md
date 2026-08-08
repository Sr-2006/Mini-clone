# Web Crawler & Mini Search Engine

A Python desktop application demonstrating OOP, Multithreading, Abstract Interfaces, Event Handling, and BFS algorithm design.

## Features
- 🌐 Multi-threaded web crawling using BFS
- 🔍 Inverted index with keyword-frequency ranking
- 💡 Tkinter GUI with dark theme, real-time log, search results
- 🧱 Modular architecture (crawler, parser, indexer, search, ui, models)

## Tech Stack
- Python 3.x, Tkinter, requests, BeautifulSoup4, lxml

## How to Run
```bash
pip install requests beautifulsoup4 lxml
cd web_crawler_project
python main.py
```
Or double-click **`run.bat`**

## Project Structure
```
web_crawler_project/
├── main.py
├── run.bat
├── setup_project.py
├── crawler/   (crawler_manager, worker, url_queue)
├── parser/    (base_parser, html_parser, link_extractor, keyword_extractor)
├── models/    (webpage, html_page)
├── indexer/   (indexer)
├── search/    (search_engine)
├── ui/        (app_ui)
└── utils/     (config, helpers)
```

## Concepts Demonstrated
| Concept | Implementation |
|---|---|
| Inheritance | `HTMLPage` extends `WebPage` |
| Abstraction | `BaseParser` (abc.ABC) → 3 concrete parsers |
| Multithreading | 5–10 `CrawlerWorker(threading.Thread)` |
| Thread Safety | `threading.Lock` + `RLock` on shared state |
| Event Handling | Tkinter button/key events + `root.after()` polling |
| BFS | `URLQueue` wrapping `queue.Queue` with (url, depth) tuples |
