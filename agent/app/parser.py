"""Query -> QueryIntent parsing via a local Ollama model.

The model does ONE narrow job: turn an English photo query into strict JSON
intent. It never sees images, never calls tools directly, and never does date
math. We force JSON output (`format: "json"`), pin a low temperature, and
validate hard. If parsing fails or is low-confidence, callers fail closed and
ask the user to clarify (CLAUDE.md §5.2).
"""

from __future__ import annotations

import json
from typing import Any

import httpx

from .config import Settings
from .schemas import QueryIntent

SYSTEM_PROMPT = """\
You are a strict query parser for a private photo library. Convert the user's \
message into a SINGLE JSON object describing what photos they want. Output JSON \
ONLY — no prose, no markdown, no explanation.

Schema (use exactly these keys):
{
  "people": [string],        // person names mentioned, lowercased. [] if none.
  "date_phrase": string|null,// the date/time wording verbatim-ish, e.g.
                             // "last summer", "June 2024", "yesterday". null if none.
  "semantic_query": string|null, // scene/object/activity for visual search, e.g.
                             // "beach", "birthday cake", "dog". null if none.
  "location": string|null,   // a named place, e.g. "Lake Tahoe". null if none.
  "confidence": number       // 0.0-1.0, how sure you are about this parse.
}

Rules:
- Do NOT compute or convert dates. Copy the user's time wording into date_phrase.
- Put people in "people"; do NOT also put their name in semantic_query.
- "semantic_query" is for what a scene looks like, not for names or dates.
- If the message is empty, off-topic, or you cannot tell what they want, set
  confidence low (<= 0.3) and leave fields null/empty.

Examples:
User: find pictures of ben
JSON: {"people":["ben"],"date_phrase":null,"semantic_query":null,"location":null,"confidence":0.95}

User: find pictures from June 2024
JSON: {"people":[],"date_phrase":"June 2024","semantic_query":null,"location":null,"confidence":0.95}

User: photos of ben at the beach last summer
JSON: {"people":["ben"],"date_phrase":"last summer","semantic_query":"beach","location":null,"confidence":0.92}

User: show me pictures from Lake Tahoe with the dog
JSON: {"people":[],"date_phrase":null,"semantic_query":"dog","location":"Lake Tahoe","confidence":0.88}
"""


class ParseError(RuntimeError):
    pass


def _extract_json(text: str) -> dict[str, Any]:
    """Best-effort: take the first {...} block if the model added stray text."""
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise


class QueryParser:
    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None) -> None:
        self._settings = settings
        self._client = client or httpx.AsyncClient(
            base_url=settings.ollama_base_url.rstrip("/"),
            timeout=settings.ollama_timeout_s,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def parse(self, query: str) -> QueryIntent:
        payload = {
            "model": self._settings.ollama_model,
            "format": "json",  # Ollama: constrain output to valid JSON.
            "stream": False,
            "options": {"temperature": self._settings.ollama_temperature},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": query},
            ],
        }
        try:
            resp = await self._client.post("/api/chat", json=payload)
            resp.raise_for_status()
        except httpx.HTTPError as exc:  # pragma: no cover - network failure path
            raise ParseError(f"Ollama request failed: {exc}") from exc

        content = resp.json().get("message", {}).get("content", "")
        try:
            raw = _extract_json(content)
        except json.JSONDecodeError as exc:
            raise ParseError(f"Model did not return JSON: {content!r}") from exc

        # Normalize people to lowercase, validate against the schema.
        if isinstance(raw.get("people"), list):
            raw["people"] = [str(p).strip().lower() for p in raw["people"] if str(p).strip()]
        try:
            return QueryIntent.model_validate(raw)
        except Exception as exc:  # pydantic ValidationError
            raise ParseError(f"Intent failed validation: {exc}") from exc
