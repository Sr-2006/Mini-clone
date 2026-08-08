"""
config.py
=========
Central configuration file for the Web Crawler & Mini Search Engine.
Stores default values, limits, and application-wide constants.
"""

# ---------------------------------------------------------------------------
# Network settings
# ---------------------------------------------------------------------------
REQUEST_TIMEOUT = 5          # seconds to wait for each HTTP request
MAX_RETRIES = 2              # number of retry attempts per URL
USER_AGENT = (
    "Mozilla/5.0 (compatible; MiniSearchBot/1.0; +https://example.com/bot)"
)

# ---------------------------------------------------------------------------
# Crawl defaults (can be overridden via GUI)
# ---------------------------------------------------------------------------
DEFAULT_MAX_DEPTH = 2        # how many hops from seed URL
DEFAULT_MAX_PAGES = 50       # maximum pages to crawl before stopping
DEFAULT_NUM_WORKERS = 5      # number of concurrent worker threads (5–10)

# Enhancement flags
DEFAULT_STRICT_DOMAIN = True    # only crawl URLs on the same domain as seed
DEFAULT_FILTER_IRRELEVANT = True # skip privacy, terms, login, etc.
USE_NLP_EXTRACTION = True        # Use spaCy for keyword extraction
CONTEXT_FILTER_THRESHOLD = 0.15  # Cosine similarity threshold for link relevance

# ---------------------------------------------------------------------------
# Ranking and Dynamic Crawl settings
# ---------------------------------------------------------------------------
RANKING_WEIGHTS = {
    "tf_idf": 1.0,
    "key_reference": 2.0,
    "semantic": 1.5,
    "freshness": 0.5
}
MAX_THREADS = 15                 # Max worker threads for AdaptiveController

# ---------------------------------------------------------------------------
# Filtering & Relevance
# ---------------------------------------------------------------------------
# URLs containing these strings will be skipped if filtering is enabled
IRRELEVANT_PATTERNS = [
    "privacy", "terms", "policy", "legal", "signup", "login", "signin",
    "help", "support", "faq", "contact", "about-us", "ads", "cookie",
    "unsubscribe", "account", "settings", "password",
    "utm_source", "utm_medium", "utm_campaign", "ref=", "source=", 
    "share", "reply", "comment", "forgot", "cart", "checkout", "cdn"
]

ALLOWED_DOMAINS = []             # If set, only crawl these domains
BLOCKED_DOMAINS = ["facebook.com", "twitter.com", "x.com", "instagram.com", "linkedin.com"]

MIN_CONTENT_WORDS = 30       # skip indexing pages with fewer than 30 words

# ---------------------------------------------------------------------------
# Index persistence
# ---------------------------------------------------------------------------
INDEX_FILE_PATH = "data/index.json"      # relative path for saved index

# ---------------------------------------------------------------------------
# UI polling interval
# ---------------------------------------------------------------------------
UI_POLL_INTERVAL_MS = 100   # root.after() poll rate in milliseconds

# ---------------------------------------------------------------------------
# Logging / display
# ---------------------------------------------------------------------------
MAX_LOG_LINES = 500          # max lines kept in the crawl-log text area
MAX_SEARCH_RESULTS = 20      # max URLs to display per search query
"""
utils/config.py  — ADDITIONS FOR SKILLMAP
==========================================
Paste the following block into your existing utils/config.py.
These constants are imported by job_detector.py and the UI.

Nothing in the original config.py needs to be removed or changed.
"""

# ──────────────────────────────────────────────────────────────────────────
# SkillMap — Supported Job Portals
# ──────────────────────────────────────────────────────────────────────────

# Seed URLs to use for each portal (pass one to the crawler to start indexing).
# The crawler will stay within the same domain, so each portal needs its own
# crawl session.
SKILLMAP_SEED_URLS: dict[str, str] = {
    "naukri":      "https://www.naukri.com/software-development-jobs",
    "internshala": "https://internshala.com/internships/computer-science-internship",
    "wellfound":   "https://wellfound.com/jobs",
    "linkedin":    "https://www.linkedin.com/jobs/search/?keywords=software+engineer&location=India",
}

# Recommended crawl settings for job portals (shallower + more pages).
# These are suggestions shown in the UI presets.
SKILLMAP_CRAWL_PRESETS: dict[str, dict] = {
    "Quick Sample (50 jobs)": {
        "max_depth": 2,
        "max_pages": 150,
        "num_workers": 4,
    },
    "Standard (200 jobs)": {
        "max_depth": 3,
        "max_pages": 500,
        "num_workers": 6,
    },
    "Deep Scan (500+ jobs)": {
        "max_depth": 4,
        "max_pages": 1500,
        "num_workers": 8,
    },
}

# Role presets shown as quick-select buttons in the SkillMap search panel.
SKILLMAP_ROLE_PRESETS: list[str] = [
    "Software Engineer",
    "Backend Developer",
    "Frontend Developer",
    "Full Stack Developer",
    "Data Scientist",
    "ML/AI Engineer",
    "Data Engineer",
    "Data Analyst",
    "DevOps Engineer",
    "Mobile Developer",
]

# Tier label → color hex for the bar chart (Tkinter canvas).
SKILLMAP_TIER_COLORS: dict[str, str] = {
    "Must Have":    "#22c55e",   # green
    "Good to Have": "#f59e0b",   # amber
    "Nice to Have": "#94a3b8",   # slate
}

# Bar chart display settings
SKILLMAP_BAR_MAX_WIDTH   = 320   # pixels — full-width bar (100 %)
SKILLMAP_BAR_HEIGHT      = 22    # pixels per bar row
SKILLMAP_BAR_GAP         = 6     # pixels between bars
SKILLMAP_CHART_PADDING_X = 20    # left/right canvas padding
SKILLMAP_CHART_PADDING_Y = 16    # top/bottom canvas padding

# Co-occurrence map settings
SKILLMAP_COOC_NODE_RADIUS  = 28   # pixels
SKILLMAP_COOC_MIN_COUNT    = 2    # minimum pair count to draw an edge
SKILLMAP_COOC_TOP_SKILLS   = 12   # how many top skills become nodes
SKILLMAP_COOC_MAX_PAIRS    = 30   # cap on drawn edges

# Path to the persisted SkillIndex JSON (relative to project root)
SKILLMAP_INDEX_PATH = "data/skill_index.json"

