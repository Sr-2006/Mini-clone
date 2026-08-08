"""
job_posting.py
--------------
Concrete data model for a single crawled job posting.

Extends HTMLPage (a regular class) with job-specific fields:
  - role      : canonical role category (e.g. "Backend Developer")
  - skills    : list of canonical skills extracted from the JD
  - company   : company name (best-effort parse from page text)
  - location  : job location string (best-effort)
  - portal    : source portal slug (e.g. "naukri", "linkedin", "internshala")

Usage:
    posting = JobPosting(
        url="https://naukri.com/job/xyz",
        title="Senior Backend Engineer at Zomato",
        text="We need Python, Django, PostgreSQL...",
        links=[],
        depth=2,
        keywords=["python", "django"],
        role="Backend Developer",
        skills=["Python", "Django", "PostgreSQL"],
        company="Zomato",
        location="Bengaluru",
        portal="naukri",
    )
"""

from models.html_page import HTMLPage


class JobPosting(HTMLPage):
    """
    A crawled job posting page with extracted structured fields.
    Inherits all base fields from HTMLPage and adds job-specific ones.
    Written as a plain class (not a dataclass) to stay compatible with
    HTMLPage regardless of its internal implementation.
    """

    def __init__(
        self,
        url: str,
        title: str,
        text: str,
        links: list,
        depth: int,
        keywords: list,
        # ── SkillMap-specific fields ───────────────────────────
        role: str    = "Software Engineer",
        skills: list = None,
        company: str = "",
        location: str = "",
        portal: str  = "unknown",
    ):
        # Initialise the parent HTMLPage with its standard fields
        super().__init__(
            url=url,
            title=title,
            text=text,
            links=links,
            depth=depth,
            keywords=keywords,
        )
        self.role     = role
        self.skills   = skills if skills is not None else []
        self.company  = company
        self.location = location
        self.portal   = portal

    # ─── Helpers ──────────────────────────────────────────────────

    def is_valid(self) -> bool:
        """Return True if this posting has at least a URL and one skill."""
        return bool(self.url) and bool(self.skills)

    def to_dict(self) -> dict:
        """Serialise to a plain dictionary (for logging / persistence)."""
        return {
            "url":      self.url,
            "title":    self.title,
            "role":     self.role,
            "skills":   self.skills,
            "company":  self.company,
            "location": self.location,
            "portal":   self.portal,
            "depth":    self.depth,
        }

    def __repr__(self) -> str:
        return (
            f"<JobPosting role={self.role!r} skills={len(self.skills)} "
            f"portal={self.portal!r} url={self.url[:60]!r}>"
        )
