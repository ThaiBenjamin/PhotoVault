"""Resolve plain-English person names to Immich personIds.

Strategy (CLAUDE.md §5.1 step 3):
  1. Apply a local alias map ("benji" -> "ben") — fully local, no LLM.
  2. Fuzzy-match against the names Immich knows (GET /people), cached briefly.
  3. If the best match is confident and unambiguous, use it. If it's ambiguous
     (several close names) or unknown, return candidates so the caller can ask
     the user to disambiguate rather than guessing.
"""

from __future__ import annotations

import time
from difflib import SequenceMatcher
from typing import Optional

from .immich_client import ImmichClient
from .schemas import PersonMatch

# Local alias map: lowercase alias -> canonical lowercase name. Extend freely;
# this is the user-owned, offline place to teach the agent nicknames.
ALIAS_MAP: dict[str, str] = {
    "benji": "ben",
    "benny": "ben",
}

# Accept as a confident, unambiguous match at/above this score.
STRONG_MATCH = 0.82
# Below this we treat a name as effectively unknown.
WEAK_MATCH = 0.55
# How close the runner-up may be before we call it ambiguous.
AMBIGUITY_GAP = 0.08

_CACHE_TTL_S = 60.0


def _norm(name: str) -> str:
    return " ".join(name.strip().lower().split())


def _score(a: str, b: str) -> float:
    """Similarity 0-1, with a boost when one name is a token of the other
    (so 'ben' matches 'Ben Carter')."""
    a, b = _norm(a), _norm(b)
    if not a or not b:
        return 0.0
    base = SequenceMatcher(None, a, b).ratio()
    a_tokens, b_tokens = set(a.split()), set(b.split())
    if a_tokens & b_tokens:
        base = max(base, 0.86)
    if b.startswith(a) or a in b_tokens:
        base = max(base, 0.9)
    return base


class PeopleResolver:
    """Caches the Immich people list and resolves names against it."""

    def __init__(self, client: ImmichClient, alias_map: Optional[dict[str, str]] = None) -> None:
        self._client = client
        self._alias_map = alias_map if alias_map is not None else ALIAS_MAP
        self._people: list[dict] = []
        self._fetched_at = 0.0

    async def _people_list(self, force: bool = False) -> list[dict]:
        if force or (time.monotonic() - self._fetched_at) > _CACHE_TTL_S:
            self._people = [p for p in await self._client.get_people() if p.get("name")]
            self._fetched_at = time.monotonic()
        return self._people

    async def candidates(self, name: str) -> list[PersonMatch]:
        """Return scored candidates for a name, best first."""
        canonical = self._alias_map.get(_norm(name), name)
        people = await self._people_list()
        matches = [
            PersonMatch(id=p["id"], name=p["name"], score=round(_score(canonical, p["name"]), 3))
            for p in people
        ]
        matches.sort(key=lambda m: m.score, reverse=True)
        return matches

    async def resolve(self, name: str) -> "PersonResolution":
        """Resolve one name to a single person, or signal unknown/ambiguous."""
        ranked = await self.candidates(name)
        if not ranked or ranked[0].score < WEAK_MATCH:
            return PersonResolution(query=name, status="unknown", candidates=ranked[:5])

        best = ranked[0]
        runner_up = ranked[1] if len(ranked) > 1 else None
        ambiguous = (
            best.score < STRONG_MATCH
            or (runner_up is not None and (best.score - runner_up.score) < AMBIGUITY_GAP
                and runner_up.score >= WEAK_MATCH)
        )
        if ambiguous:
            close = [m for m in ranked if best.score - m.score < AMBIGUITY_GAP and m.score >= WEAK_MATCH]
            return PersonResolution(query=name, status="ambiguous", candidates=close[:5])
        return PersonResolution(query=name, status="resolved", person=best, candidates=ranked[:5])


class PersonResolution:
    """Outcome of resolving a single name."""

    def __init__(
        self,
        query: str,
        status: str,  # "resolved" | "ambiguous" | "unknown"
        person: Optional[PersonMatch] = None,
        candidates: Optional[list[PersonMatch]] = None,
    ) -> None:
        self.query = query
        self.status = status
        self.person = person
        self.candidates = candidates or []

    @property
    def ok(self) -> bool:
        return self.status == "resolved" and self.person is not None
