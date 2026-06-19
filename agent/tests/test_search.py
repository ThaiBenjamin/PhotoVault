"""End-to-end orchestration tests with fakes for parser/immich/people.

Covers the must-have query types and the fail-closed clarification paths
(CLAUDE.md §11).
"""

import pytest

from app.parser import ParseError
from app.people import PersonResolution
from app.schemas import PersonMatch, QueryIntent
from app.search import SearchService


class FakeParser:
    def __init__(self, intent=None, error=False):
        self._intent = intent
        self._error = error

    async def parse(self, query):
        if self._error:
            raise ParseError("boom")
        return self._intent


class FakePeople:
    def __init__(self, mapping):
        # name -> PersonResolution
        self._mapping = mapping

    async def resolve(self, name):
        return self._mapping[name]


class FakeImmich:
    def __init__(self):
        self.metadata_calls = []
        self.smart_calls = []

    async def search_metadata(self, body):
        self.metadata_calls.append(body)
        return {"assets": {"total": 2, "items": [
            {"id": "a1", "type": "IMAGE", "fileCreatedAt": "2024-06-10T12:00:00Z"},
            {"id": "a2", "type": "IMAGE", "fileCreatedAt": "2024-06-12T12:00:00Z"},
        ]}}

    async def search_smart(self, body):
        self.smart_calls.append(body)
        return {"assets": {"total": 1, "items": [
            {"id": "b1", "type": "IMAGE", "fileCreatedAt": "2025-07-01T12:00:00Z"},
        ]}}


def _service(settings, intent, people=None, error=False):
    immich = FakeImmich()
    svc = SearchService(
        settings,
        FakeParser(intent, error=error),
        immich,
        FakePeople(people or {}),
    )
    return svc, immich


def _resolved(name, pid):
    return PersonResolution(name, "resolved", person=PersonMatch(id=pid, name=name.title(), score=0.95))


async def test_person_only_uses_metadata(settings):
    intent = QueryIntent(people=["ben"], confidence=0.95)
    svc, immich = _service(settings, intent, {"ben": _resolved("ben", "p1")})
    resp = await svc.search("find pictures of ben")
    assert not resp.needs_clarification
    assert resp.total == 2
    assert immich.metadata_calls[0]["personIds"] == ["p1"]
    assert not immich.smart_calls


async def test_date_only_metadata_range(settings):
    intent = QueryIntent(date_phrase="June 2024", confidence=0.95)
    svc, immich = _service(settings, intent)
    resp = await svc.search("find pictures from June 2024")
    body = immich.metadata_calls[0]
    assert body["takenAfter"].startswith("2024-06-01")
    assert body["takenBefore"].startswith("2024-07-01")
    assert "personIds" not in body
    assert resp.total == 2


async def test_person_date_semantic_combine_smart(settings):
    intent = QueryIntent(
        people=["ben"], date_phrase="last summer", semantic_query="beach", confidence=0.9
    )
    svc, immich = _service(settings, intent, {"ben": _resolved("ben", "p1")})
    resp = await svc.search("photos of ben at the beach last summer")
    assert immich.smart_calls, "semantic query should use smart search"
    body = immich.smart_calls[0]
    assert body["query"] == "beach"
    assert body["personIds"] == ["p1"]
    assert body["takenAfter"].startswith("2025-06-01")
    assert resp.total == 1


async def test_low_confidence_asks_to_clarify(settings):
    intent = QueryIntent(semantic_query="stuff", confidence=0.2)
    svc, _ = _service(settings, intent)
    resp = await svc.search("uhh stuff")
    assert resp.needs_clarification
    assert "not sure" in resp.message.lower()


async def test_unknown_person_asks_to_clarify(settings):
    intent = QueryIntent(people=["zoltan"], confidence=0.95)
    svc, immich = _service(
        settings, intent, {"zoltan": PersonResolution("zoltan", "unknown", candidates=[])}
    )
    resp = await svc.search("pictures of zoltan")
    assert resp.needs_clarification
    assert not immich.metadata_calls
    assert "zoltan" in resp.message


async def test_ambiguous_person_returns_candidates(settings):
    cands = [PersonMatch(id="1", name="Jon", score=0.8), PersonMatch(id="2", name="Jan", score=0.78)]
    intent = QueryIntent(people=["jen"], confidence=0.95)
    svc, _ = _service(settings, intent, {"jen": PersonResolution("jen", "ambiguous", candidates=cands)})
    resp = await svc.search("pictures of jen")
    assert resp.needs_clarification
    assert len(resp.person_candidates) == 2


async def test_parse_error_fails_closed(settings):
    svc, immich = _service(settings, None, error=True)
    resp = await svc.search("???")
    assert resp.needs_clarification
    assert not immich.metadata_calls


async def test_bad_date_fails_closed(settings):
    intent = QueryIntent(date_phrase="when the vibes were good", confidence=0.9)
    svc, immich = _service(settings, intent)
    resp = await svc.search("photos when the vibes were good")
    assert resp.needs_clarification
    assert not immich.metadata_calls
