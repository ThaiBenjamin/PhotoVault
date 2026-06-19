"""Search orchestration: query -> intent -> Immich calls -> results.

Implements the flow in CLAUDE.md §5.1. Fails closed: anything uncertain (low
parse confidence, unknown/ambiguous person, unparseable date) returns a
clarification response instead of running a broad or wrong query.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from .config import Settings
from .dates import resolve_date_phrase
from .immich_client import ImmichClient
from .parser import ParseError, QueryParser
from .people import PeopleResolver
from .schemas import (
    QueryIntent,
    SearchResponse,
    SearchResultAsset,
)

log = logging.getLogger("photovault.search")


def _clarify(query: str, intent: QueryIntent, message: str, candidates=None) -> SearchResponse:
    return SearchResponse(
        query=query,
        intent=intent,
        needs_clarification=True,
        message=message,
        person_candidates=candidates or [],
    )


class SearchService:
    def __init__(
        self,
        settings: Settings,
        parser: QueryParser,
        immich: ImmichClient,
        people: PeopleResolver,
    ) -> None:
        self._settings = settings
        self._parser = parser
        self._immich = immich
        self._people = people

    def _asset_from_item(self, item: dict[str, Any]) -> SearchResultAsset:
        asset_id = item["id"]
        return SearchResultAsset(
            id=asset_id,
            thumbnail_url=f"/api/thumbnail/{asset_id}",
            deep_link=f"{self._settings.immich_public_url_clean}/photos/{asset_id}",
            captured_at=item.get("fileCreatedAt") or item.get("localDateTime"),
            type=item.get("type"),
        )

    @staticmethod
    def _items(result: dict[str, Any]) -> tuple[list[dict], int]:
        assets = result.get("assets", {}) if isinstance(result, dict) else {}
        items = assets.get("items", []) if isinstance(assets, dict) else []
        total = assets.get("total", len(items)) if isinstance(assets, dict) else len(items)
        return items, total

    async def search(self, query: str) -> SearchResponse:
        # 1. Parse -------------------------------------------------------------
        try:
            intent = await self._parser.parse(query)
        except ParseError as exc:
            log.info("parse failed: %s", exc)
            return _clarify(
                query,
                QueryIntent(),
                "I couldn't understand that. Try a person, a date, or a place — "
                "e.g. \"photos of Ben at the beach last summer\".",
            )

        log.info("intent: %s", intent.model_dump())

        if intent.is_empty() or intent.confidence < self._settings.agent_min_confidence:
            return _clarify(
                query,
                intent,
                "I'm not sure what you meant — did you mean a person, a date, or a place?",
            )

        # 2. Resolve people ----------------------------------------------------
        person_ids: list[str] = []
        for name in intent.people:
            resolution = await self._people.resolve(name)
            if resolution.ok:
                person_ids.append(resolution.person.id)  # type: ignore[union-attr]
            elif resolution.status == "ambiguous":
                return _clarify(
                    query, intent,
                    f"Which \"{name}\" did you mean?", candidates=resolution.candidates,
                )
            else:  # unknown
                return _clarify(
                    query, intent,
                    f"I don't know anyone named \"{name}\" yet. "
                    "Name them in Immich (or add an alias) and try again.",
                    candidates=resolution.candidates,
                )

        # 3. Resolve dates -----------------------------------------------------
        try:
            date_range = resolve_date_phrase(
                intent.date_phrase,
                hemisphere=self._settings.agent_hemisphere,
            )
        except ValueError:
            return _clarify(
                query, intent,
                f"I couldn't pin down the date \"{intent.date_phrase}\". "
                "Try something like \"June 2024\" or \"last summer\".",
            )

        # 4. Build Immich search body -----------------------------------------
        body: dict[str, Any] = {"size": self._settings.agent_max_results}
        if person_ids:
            body["personIds"] = person_ids
        if date_range:
            body["takenAfter"] = date_range.taken_after.isoformat()
            body["takenBefore"] = date_range.taken_before.isoformat()

        # 5. Choose search mode: smart (CLIP) when there's a scene; else metadata
        if intent.semantic_query:
            body["query"] = intent.semantic_query
            result = await self._immich.search_smart(body)
        else:
            result = await self._immich.search_metadata(body)

        items, total = self._items(result)
        assets = [self._asset_from_item(it) for it in items]

        descr = _describe(intent, date_range.label if date_range else None)
        message = (
            f"Found {total} result{'s' if total != 1 else ''}{descr}."
            if assets else f"No photos matched{descr}."
        )
        return SearchResponse(
            query=query, intent=intent, assets=assets, total=total, message=message
        )


def _describe(intent: QueryIntent, date_label: Optional[str]) -> str:
    parts = []
    if intent.people:
        parts.append("of " + ", ".join(intent.people))
    if intent.semantic_query:
        parts.append(f"matching \"{intent.semantic_query}\"")
    if intent.location:
        parts.append(f"in {intent.location}")
    if date_label:
        parts.append(f"from {date_label}")
    return (" " + " ".join(parts)) if parts else ""
