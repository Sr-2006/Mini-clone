# Project Context

## Overview
This repository implements a Python-based web crawler and mini search engine with a desktop GUI. It combines multithreaded crawling, HTML parsing, inverted-index search, and a skill/job mapping feature that extracts jobs and skills from job portals.

## Tech Stack
- Python 3.x
- Tkinter for desktop UI
- `requests` for HTTP fetching
- `beautifulsoup4` and `lxml` for HTML parsing
- `queue`, `threading`, and `collections` for concurrency and data structures
- Optional / enhancement dependencies referenced in project setup:
  - `spacy`
  - `scikit-learn`
  - `textblob`
  - `selenium` (conditional Selenium support)

## Core Functionalities
- Multithreaded web crawling with BFS-style URL frontier
- Thread-safe URL queue and shared state management
- Page fetching and HTML parsing
- Keyword extraction and search index building
- Inverted index search with ranked results
- SkillMap/job extraction dashboard for job portal analysis
- Persistent index storage to `data/index.json`
- Tkinter GUI with controls, live crawl log, search panel, and SkillMap tab

## Methodologies and Patterns
- Object-oriented architecture with package separation
- Abstract parser interface via `BaseParser`
- Concrete parser implementations for HTML parsing and content extraction
- BFS crawling using `URLQueue` and depth-limited exploration
- Worker pool of daemon threads managed by `CrawlerManager`
- Thread-safe shared data using `threading.Lock` and `threading.RLock`
- Event-driven GUI updates through `root.after()` polling and queue-based worker messaging
- Modular indexing layer with inverted index and frequency ranking
- Search engine with multi-keyword AND semantics and combined ranking
- SkillMap analytics with role/skill demand indexing and co-occurrence mapping

## Features
- Seed URL crawling with depth limit and page limit controls
- Multiple concurrent crawler workers
- Strict same-domain crawling and irrelevant URL filtering
- Keyword search over indexed content
- Search results ranked by frequency and relevance
- GUI for starting/stopping crawls, searching, and viewing logs
- SkillMap tab for job skill demand insights
- Index persistence across sessions
- Optional Selenium fallback for dynamic page fetching

## Dependencies
- `requests`
- `beautifulsoup4`
- `lxml`
- Standard Python libraries: `threading`, `queue`, `tkinter`, `json`, `os`, `collections`, `typing`
- Optional:
  - `spacy`
  - `scikit-learn`
  - `textblob`
  - `selenium`

## Project Structure
```
web_crawler_project_real/
├── main.py
├── README.md
├── run.bat
├── setup_project.py
├── project_context.md
├── crawler/
│   ├── __init__.py
│   ├── adaptive_controller.py
│   ├── crawler_manager.py
│   ├── job_detector.py
│   ├── url_queue.py
│   ├── worker.py
├── data/
│   ├── index.json
│   ├── skill_index.json
├── indexer/
│   ├── __init__.py
│   ├── indexer.py
│   ├── skill_index.py
├── models/
│   ├── __init__.py
│   ├── html_page.py
│   ├── job_posting.py
│   ├── webpage.py
├── parser/
│   ├── __init__.py
│   ├── base_parser.py
│   ├── html_parser.py
│   ├── keyword_extractor.py
│   ├── link_extractor.py
│   ├── semantic_analyzer.py
│   ├── skill_extractor.py
├── search/
│   ├── __init__.py
│   ├── ranking_engine.py
│   ├── search_engine.py
│   ├── skill_ranker.py
├── tests/
│   ├── test_enhanced_filters.py
├── ui/
│   ├── __init__.py
│   ├── app_ui.py
│   ├── skillmap_tab.py
├── utils/
│   ├── __init__.py
│   ├── config.py
│   ├── context_filter.py
│   ├── helpers.py
│   ├── noise_filter.py
│   ├── priority_scorer.py
│   ├── selenium_fetcher.py
```

## Important Files
- `main.py` — application entry point, GUI startup, and graceful shutdown handling
- `setup_project.py` — bootstrap script for folder structure and initial data file creation
- `ui/app_ui.py` — main Tkinter application and event wiring
- `crawler/crawler_manager.py` — worker orchestration, crawl lifecycle, and shared state management
- `crawler/worker.py` — page fetch, parse, index, and link discovery loop
- `indexer/indexer.py` — thread-safe inverted index and persistence
- `search/search_engine.py` — query parsing and ranked result generation
- `indexer/skill_index.py` — skill/job index and demand analytics
- `search/skill_ranker.py` — skill ranking and co-occurrence analysis for SkillMap
- `utils/config.py` — application constants, filtering rules, and UI settings

## Summary
This project is a modular Python desktop crawler/search system that demonstrates practical use of multithreading, search indexing, and GUI-driven control. It also includes a job-skill analysis extension, making it suitable for exploratory skill extraction from job postings and data-driven search experiments.
