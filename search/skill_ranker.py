"""
skill_ranker.py
---------------
Query interface over SkillIndex. Answers the two core SkillMap questions:

  1. "What skills should I learn for role X?" 
     → ranked list of (skill, demand_pct, tier)

  2. "Which skills always appear together?"
     → co-occurrence pairs for the visual map

Also provides summary statistics for the dashboard header.

Usage:
    ranker = SkillRanker(skill_index)

    results = ranker.rank_skills_for_role("Backend Developer")
    for skill, pct, tier in results:
        print(f"{skill}: {pct:.0%}  [{tier}]")

    pairs = ranker.get_cooccurrence_pairs("Backend Developer")
"""

from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from indexer.skill_index import SkillIndex


# Demand tier thresholds
TIER_HIGH   = 0.60   # ≥ 60%  → "Must Have"
TIER_MEDIUM = 0.30   # ≥ 30%  → "Good to Have"
                     # < 30%  → "Nice to Have"


def _tier(pct: float) -> str:
    if pct >= TIER_HIGH:
        return "Must Have"
    if pct >= TIER_MEDIUM:
        return "Good to Have"
    return "Nice to Have"


class SkillRanker:
    """
    Read-only query layer over SkillIndex.
    Stateless beyond holding a reference to the index.
    """

    def __init__(self, skill_index: "SkillIndex"):
        self._index = skill_index

    # ─── Core queries ─────────────────────────────────────────────

    def rank_skills_for_role(
        self,
        role: str,
        top_n: int = 20,
    ) -> list[tuple[str, float, str]]:
        """
        Return top-N skills for the given role ranked by demand percentage.

        :param role:  Canonical role string (must match SkillExtractor.extract_role output).
        :param top_n: Maximum skills to return.
        :return:      List of (skill, percentage, tier) tuples.
                      percentage is 0.0–1.0.  tier is "Must Have" / "Good to Have" / "Nice to Have".
        """
        raw = self._index.get_role_stats(role, top_n=top_n)
        return [(skill, pct, _tier(pct)) for skill, pct in raw]

    def rank_global_skills(self, top_n: int = 25) -> list[tuple[str, float, str]]:
        """
        Return overall skill demand across all roles.
        Useful for the "All Roles" / global dashboard view.
        """
        raw = self._index.get_global_skill_demand(top_n=top_n)
        return [(skill, pct, _tier(pct)) for skill, pct in raw]

    def get_cooccurrence_pairs(
        self,
        role: str | None = None,
        top_skills: int = 12,
        min_count: int = 2,
        max_pairs: int = 30,
    ) -> list[tuple[str, str, int]]:
        """
        Return skill co-occurrence pairs for the given role (or globally).

        :param role:       If provided, restrict to that role's top skills.
        :param top_skills: Number of top skills to consider for the map nodes.
        :param min_count:  Minimum co-occurrence count to include a pair.
        :param max_pairs:  Cap on returned pairs (keeps the visual readable).
        :return:           List of (skill_a, skill_b, count) triples.
        """
        pairs = self._index.get_cooccurrence(
            role=role, top_skills=top_skills, min_count=min_count
        )
        return pairs[:max_pairs]

    # ─── Dashboard summary stats ───────────────────────────────────

    def get_summary(self) -> dict:
        """
        Return a flat dict of headline numbers for the dashboard header.

        Keys:
          total_jobs    – total job postings indexed
          total_roles   – number of distinct roles seen
          total_skills  – number of distinct skills seen
          top_skill     – most demanded skill globally (or "" if empty)
          top_role      – role with most postings (or "" if empty)
        """
        total_jobs   = self._index.get_total_jobs()
        roles        = self._index.get_all_roles()
        global_top   = self._index.get_global_skill_demand(top_n=1)
        top_skill    = global_top[0][0] if global_top else ""
        top_role     = ""

        if roles:
            top_role = max(roles, key=lambda r: self._index.get_role_job_count(r))

        # Count distinct skills across all roles
        global_skills = self._index.get_global_skill_demand(top_n=1000)
        total_skills  = len(global_skills)

        return {
            "total_jobs":   total_jobs,
            "total_roles":  len(roles),
            "total_skills": total_skills,
            "top_skill":    top_skill,
            "top_role":     top_role,
        }

    def get_available_roles(self) -> list[str]:
        """Return all roles that have indexed data, sorted alphabetically."""
        return self._index.get_all_roles()

    def role_has_data(self, role: str) -> bool:
        """Return True if the given role has at least one indexed posting."""
        return self._index.get_role_job_count(role) > 0
