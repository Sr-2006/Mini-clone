"""
skill_index.py
--------------
Thread-safe inverted index purpose-built for SkillMap.

Stores:
  skill → set of job URLs that mention it          (for demand %)
  role  → { skill → count }                        (for per-role ranking)
  (skill_a, skill_b) → co-occurrence count         (for the co-occurrence map)

Persists to data/skill_index.json so stats survive between crawl sessions.

Usage:
    idx = SkillIndex()
    idx.add_job(url="https://naukri.com/job/123",
                role="Backend Developer",
                skills=["Python", "Django", "PostgreSQL"])
    idx.save()

    stats = idx.get_role_stats("Backend Developer")
    # → [("Python", 0.87), ("Django", 0.61), ...]
"""

import json
import os
import threading
from collections import defaultdict
from typing import Optional


_DATA_DIR  = os.path.join(os.path.dirname(__file__), "..", "data")
_INDEX_FILE = os.path.join(_DATA_DIR, "skill_index.json")


class SkillIndex:
    """Thread-safe skill demand index."""

    def __init__(self):
        self._lock = threading.RLock()

        # skill → set of URLs
        self._skill_urls: dict[str, set[str]] = defaultdict(set)

        # role → skill → count of job postings that mention it
        self._role_skill_count: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))

        # role → total number of job postings seen
        self._role_total: dict[str, int] = defaultdict(int)

        # (skill_a, skill_b) → co-occurrence count (order-independent)
        self._cooccurrence: dict[tuple[str, str], int] = defaultdict(int)

        # total unique jobs indexed
        self._total_jobs: int = 0

        # all seen URLs (dedup guard)
        self._seen_urls: set[str] = set()

        self.load()

    # ─── Write ────────────────────────────────────────────────────

    def add_job(self, url: str, role: str, skills: list[str]) -> None:
        """
        Index one job posting.

        :param url:    Canonical URL of the job posting page.
        :param role:   Normalized role name (from SkillExtractor.extract_role).
        :param skills: List of canonical skill names extracted from the JD.
        """
        if not skills:
            return

        with self._lock:
            if url in self._seen_urls:
                return
            self._seen_urls.add(url)
            self._total_jobs += 1

            # skill → URL mapping
            for skill in skills:
                self._skill_urls[skill].add(url)

            # role-level skill counts
            self._role_total[role] += 1
            for skill in skills:
                self._role_skill_count[role][skill] += 1

            # co-occurrence: every pair of skills in this posting
            skill_list = sorted(set(skills))
            for i in range(len(skill_list)):
                for j in range(i + 1, len(skill_list)):
                    key = (skill_list[i], skill_list[j])
                    self._cooccurrence[key] += 1

    # ─── Read ─────────────────────────────────────────────────────

    def get_role_stats(self, role: str, top_n: int = 20) -> list[tuple[str, float]]:
        """
        Return top-N skills for a role sorted by demand percentage.

        :param role:  Canonical role name.
        :param top_n: How many skills to return.
        :return:      List of (skill, percentage) tuples, e.g. [("Python", 0.87), ...]
        """
        with self._lock:
            total = self._role_total.get(role, 0)
            if total == 0:
                return []
            skill_counts = self._role_skill_count.get(role, {})
            ranked = sorted(skill_counts.items(), key=lambda x: x[1], reverse=True)
            return [(skill, count / total) for skill, count in ranked[:top_n]]

    def get_all_roles(self) -> list[str]:
        """Return all roles that have at least one indexed job."""
        with self._lock:
            return sorted(self._role_total.keys())

    def get_role_job_count(self, role: str) -> int:
        """Return total postings indexed for this role."""
        with self._lock:
            return self._role_total.get(role, 0)

    def get_total_jobs(self) -> int:
        with self._lock:
            return self._total_jobs

    def get_cooccurrence(
        self,
        role: Optional[str] = None,
        top_skills: int = 10,
        min_count: int = 2,
    ) -> list[tuple[str, str, int]]:
        """
        Return co-occurrence pairs sorted by frequency.

        If role is provided, restrict to skills that appear in that role's
        top-N list so the map stays focused.

        :return: List of (skill_a, skill_b, count) triples.
        """
        with self._lock:
            if role:
                top = {s for s, _ in self.get_role_stats(role, top_n=top_skills)}
                pairs = [
                    (a, b, c)
                    for (a, b), c in self._cooccurrence.items()
                    if a in top and b in top and c >= min_count
                ]
            else:
                pairs = [
                    (a, b, c)
                    for (a, b), c in self._cooccurrence.items()
                    if c >= min_count
                ]
            return sorted(pairs, key=lambda x: x[2], reverse=True)

    def get_global_skill_demand(self, top_n: int = 30) -> list[tuple[str, float]]:
        """
        Return overall skill demand across all roles.

        :return: List of (skill, percentage_of_all_jobs) tuples.
        """
        with self._lock:
            if self._total_jobs == 0:
                return []
            ranked = sorted(
                self._skill_urls.items(),
                key=lambda x: len(x[1]),
                reverse=True,
            )
            return [(skill, len(urls) / self._total_jobs) for skill, urls in ranked[:top_n]]

    # ─── Persistence ──────────────────────────────────────────────

    def save(self) -> None:
        """Persist the index to disk as JSON."""
        os.makedirs(_DATA_DIR, exist_ok=True)
        with self._lock:
            payload = {
                "total_jobs": self._total_jobs,
                "seen_urls": list(self._seen_urls),
                "skill_urls": {k: list(v) for k, v in self._skill_urls.items()},
                "role_skill_count": {
                    role: dict(skills)
                    for role, skills in self._role_skill_count.items()
                },
                "role_total": dict(self._role_total),
                "cooccurrence": {
                    f"{a}|||{b}": c for (a, b), c in self._cooccurrence.items()
                },
            }
        with open(_INDEX_FILE, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)

    def load(self) -> None:
        """Load a previously saved index from disk (silently no-ops if missing)."""
        if not os.path.exists(_INDEX_FILE):
            return
        try:
            with open(_INDEX_FILE, "r", encoding="utf-8") as f:
                payload = json.load(f)
            with self._lock:
                self._total_jobs = payload.get("total_jobs", 0)
                self._seen_urls  = set(payload.get("seen_urls", []))
                self._skill_urls = defaultdict(
                    set,
                    {k: set(v) for k, v in payload.get("skill_urls", {}).items()},
                )
                self._role_skill_count = defaultdict(
                    lambda: defaultdict(int),
                    {
                        role: defaultdict(int, skills)
                        for role, skills in payload.get("role_skill_count", {}).items()
                    },
                )
                self._role_total = defaultdict(int, payload.get("role_total", {}))
                self._cooccurrence = defaultdict(
                    int,
                    {
                        tuple(k.split("|||")): v   # type: ignore[misc]
                        for k, v in payload.get("cooccurrence", {}).items()
                    },
                )
        except (json.JSONDecodeError, KeyError, ValueError):
            # Corrupt file — start fresh
            pass

    def reset(self) -> None:
        """Clear all data (used before a fresh crawl if requested)."""
        with self._lock:
            self._skill_urls.clear()
            self._role_skill_count.clear()
            self._role_total.clear()
            self._cooccurrence.clear()
            self._seen_urls.clear()
            self._total_jobs = 0
        if os.path.exists(_INDEX_FILE):
            os.remove(_INDEX_FILE)
