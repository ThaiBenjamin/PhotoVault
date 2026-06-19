import pytest

from app.people import PeopleResolver


class FakeImmich:
    def __init__(self, people):
        self._people = people

    async def get_people(self):
        return self._people


@pytest.fixture
def resolver():
    people = [
        {"id": "1", "name": "Ben Carter"},
        {"id": "2", "name": "Bella"},
        {"id": "3", "name": "Sarah Kim"},
    ]
    return PeopleResolver(FakeImmich(people))


async def test_exact_token_resolves(resolver):
    res = await resolver.resolve("ben")
    assert res.ok
    assert res.person.id == "1"


async def test_alias_resolves(resolver):
    res = await resolver.resolve("benji")  # alias -> ben
    assert res.ok
    assert res.person.id == "1"


async def test_unknown_name(resolver):
    res = await resolver.resolve("zoltan")
    assert res.status == "unknown"
    assert not res.ok


async def test_ambiguous_close_names():
    people = [
        {"id": "1", "name": "Jon"},
        {"id": "2", "name": "Jan"},
    ]
    r = PeopleResolver(FakeImmich(people))
    res = await r.resolve("jen")
    assert res.status in {"ambiguous", "unknown"}
    assert not res.ok
