"""Pydantic models for query intent and search results.

The LLM is constrained to emit exactly `QueryIntent`. Note we deliberately ask
it for a natural-language `date_phrase` rather than computed dates: date math is
done deterministically in `dates.py`, not trusted to a small local model.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class QueryIntent(BaseModel):
    """Structured intent extracted from a plain-English query by the LLM."""

    people: list[str] = Field(
        default_factory=list,
        description="Person names mentioned, e.g. ['ben']. Empty if none.",
    )
    date_phrase: Optional[str] = Field(
        default=None,
        description="Raw date/time language, e.g. 'last summer', 'June 2024'. Null if none.",
    )
    semantic_query: Optional[str] = Field(
        default=None,
        description="Scene/object/place description for CLIP search, e.g. 'beach'. Null if none.",
    )
    location: Optional[str] = Field(
        default=None,
        description="Named place if any, e.g. 'Lake Tahoe'. Null if none.",
    )
    confidence: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="How confident the parse is (0-1). Low -> agent asks to clarify.",
    )

    def is_empty(self) -> bool:
        return not (self.people or self.date_phrase or self.semantic_query or self.location)


class ResolvedDateRange(BaseModel):
    """Concrete ISO date range produced by dates.py from a date_phrase."""

    taken_after: datetime
    taken_before: datetime
    label: str  # human-readable, e.g. "June 2024"


class PersonMatch(BaseModel):
    id: str
    name: str
    score: float  # fuzzy-match score 0-1


class SearchResultAsset(BaseModel):
    id: str
    # Proxied through the agent so the Immich API key never reaches the browser.
    thumbnail_url: str
    # Opens the asset in the Immich web UI (browser hits Immich directly).
    deep_link: str
    captured_at: Optional[datetime] = None
    type: Optional[str] = None  # IMAGE / VIDEO


class SearchResponse(BaseModel):
    query: str
    intent: QueryIntent
    assets: list[SearchResultAsset] = Field(default_factory=list)
    total: int = 0
    # Set when we cannot proceed and need user input instead of guessing.
    needs_clarification: bool = False
    message: Optional[str] = None
    # When a name is ambiguous, we hand back candidates for the user to pick.
    person_candidates: list[PersonMatch] = Field(default_factory=list)


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
