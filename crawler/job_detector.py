"""
job_detector.py
---------------
Determines whether a crawled page is an individual job posting (as opposed to
a listing page, homepage, or unrelated content) and identifies which portal
it belongs to.

This is the gating check in CrawlerWorker — only confirmed job pages get
passed to SkillExtractor and SkillIndex.

Usage:
    detector = JobDetector()

    portal = detector.get_portal("https://www.naukri.com/job-listings/backend-engineer-zomato-bangalore")
    # → "naukri"

    if detector.is_job_page(url, title, text):
        # extract skills and index
        ...
"""

import re
from urllib.parse import urlparse


# ──────────────────────────────────────────────────────────────
# Supported portals: slug → URL hostname patterns
# ──────────────────────────────────────────────────────────────
PORTAL_PATTERNS: dict[str, list[str]] = {
    "naukri":      ["naukri.com"],
    "linkedin":    ["linkedin.com"],
    "internshala": ["internshala.com"],
    "wellfound":   ["wellfound.com", "angel.co"],
    "instahyre":   ["instahyre.com"],
    "hirist":      ["hirist.tech", "hirist.com"],
    "foundit":     ["foundit.in", "monster.com"],
}

# URL path fragments that strongly indicate a job DETAIL page
# (as opposed to search results or listing pages)
_JOB_URL_SIGNALS: dict[str, list[str]] = {
    "naukri":      [r"/job-listings/", r"/jobs/view/"],
    "linkedin":    [r"/jobs/view/"],
    "internshala": [r"/internship/detail/", r"/jobs/detail/"],
    "wellfound":   [r"/jobs/", r"/l/"],
    "instahyre":   [r"/j/"],
    "hirist":      [r"/job/"],
    "foundit":     [r"/job-detail/", r"/jobs/"],
}

# Text tokens that appear in job description pages
_JOB_TEXT_SIGNALS = [
    "responsibilities", "requirements", "qualifications",
    "skills required", "about the role", "what you'll do",
    "what we're looking for", "job description", "key responsibilities",
    "minimum qualifications", "preferred qualifications",
    "years of experience", "we are looking for", "you will",
    "bachelor's degree", "b.tech", "b.e.", "stipend", "lpa", "ctc",
    "apply now", "easy apply",
]

# Minimum number of text signals needed to call a page a JD
_MIN_TEXT_SIGNALS = 2


class JobDetector:
    """
    Lightweight heuristic classifier for job posting pages.
    No ML needed — URL structure + text fingerprints are sufficient.
    """

    def __init__(self):
        # Pre-compile URL signal patterns for speed
        self._url_regexes: dict[str, list[re.Pattern]] = {
            portal: [re.compile(p, re.IGNORECASE) for p in patterns]
            for portal, patterns in _JOB_URL_SIGNALS.items()
        }

    # ─── Public API ───────────────────────────────────────────────

    def get_portal(self, url: str) -> str:
        """
        Identify which job portal this URL belongs to.

        :return: Portal slug string, or "unknown" if not matched.
        """
        host = urlparse(url).netloc.lower().replace("www.", "")
        for portal, hostnames in PORTAL_PATTERNS.items():
            if any(host == h or host.endswith("." + h) for h in hostnames):
                return portal
        return "unknown"

    def is_supported_portal(self, url: str) -> bool:
        """Return True if the URL is from a known job portal."""
        return self.get_portal(url) != "unknown"

    def is_job_page(self, url: str, title: str, text: str) -> bool:
        """
        Return True if this page is an individual job/internship posting.

        Strategy:
          1. Must be from a supported portal.
          2. URL path should match the portal's job-detail pattern.
          3. Page text should contain enough JD-specific signals.

        :param url:   Full URL of the page.
        :param title: Page <title> text.
        :param text:  Cleaned body text of the page.
        :return:      True if this is a job posting page.
        """
        portal = self.get_portal(url)
        if portal == "unknown":
            return False

        # URL structure check
        if not self._url_matches_job_pattern(url, portal):
            # Fallback: allow if the title looks like a job title
            # (catches portals that don't use predictable URL patterns)
            if not self._title_looks_like_job(title):
                return False

        # Text content check
        return self._text_has_jd_signals(text)

    def extract_company(self, text: str, title: str) -> str:
        """
        Best-effort extraction of company name from page content.

        Tries common patterns like "at CompanyName", "| CompanyName",
        or the trailing part of the page title.

        :return: Company name string, or "" if not found.
        """
        # Pattern: "Senior Engineer at Zomato" or "Backend Dev | Swiggy"
        for pat in [
            r"\bat\s+([A-Z][A-Za-z0-9 &.-]{1,40})",
            r"\|\s*([A-Z][A-Za-z0-9 &.-]{1,40})\s*(?:\||$)",
            r"-\s*([A-Z][A-Za-z0-9 &.-]{1,40})\s*(?:-|$)",
        ]:
            m = re.search(pat, title)
            if m:
                candidate = m.group(1).strip()
                # Filter out generic words that are not company names
                if candidate.lower() not in {
                    "india", "bangalore", "mumbai", "delhi", "hyderabad",
                    "remote", "full time", "part time", "internship", "job",
                }:
                    return candidate

        return ""

    def extract_location(self, text: str) -> str:
        """
        Best-effort extraction of job location from page text.

        :return: Location string, or "" if not found.
        """
        indian_cities = [
            "Bangalore", "Bengaluru", "Mumbai", "Delhi", "Hyderabad",
            "Chennai", "Pune", "Kolkata", "Noida", "Gurugram", "Gurgaon",
            "Ahmedabad", "Jaipur", "Chandigarh", "Kochi", "Remote",
        ]
        text_lower = text.lower()
        for city in indian_cities:
            if city.lower() in text_lower:
                return city
        return ""

    # ─── Private helpers ──────────────────────────────────────────

    def _url_matches_job_pattern(self, url: str, portal: str) -> bool:
        patterns = self._url_regexes.get(portal, [])
        return any(p.search(url) for p in patterns)

    def _title_looks_like_job(self, title: str) -> bool:
        """True if the title looks like a job listing (not a search page)."""
        t = title.lower()
        generic_page_words = [
            "jobs in", "search", "find jobs", "browse", "latest jobs",
            "job openings", "careers at", "home", "login", "sign in",
        ]
        if any(w in t for w in generic_page_words):
            return False

        job_title_words = [
            "engineer", "developer", "analyst", "scientist", "manager",
            "intern", "designer", "architect", "lead", "consultant",
        ]
        return any(w in t for w in job_title_words)

    def _text_has_jd_signals(self, text: str) -> bool:
        """True if enough JD-specific tokens appear in the text."""
        text_lower = text.lower()
        count = sum(1 for sig in _JOB_TEXT_SIGNALS if sig in text_lower)
        return count >= _MIN_TEXT_SIGNALS
