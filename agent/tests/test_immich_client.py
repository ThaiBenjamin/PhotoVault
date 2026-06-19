"""Allow-list / read-only enforcement tests.

Proves CLAUDE.md §11: a write call from the agent's client is rejected before it
can leave the process — independent of whatever scope the API key happens to have.
"""

import httpx
import pytest

from app.immich_client import DisallowedEndpointError, ImmichClient, is_allowed


@pytest.mark.parametrize(
    "method,path",
    [
        ("POST", "/search/metadata"),
        ("POST", "/search/smart"),
        ("GET", "/people"),
        ("GET", "/people/abc-123"),
        ("GET", "/assets/abc-123"),
        ("GET", "/assets/abc-123/thumbnail"),
        ("GET", "/api/assets/abc-123/thumbnail"),  # /api prefix tolerated
        ("GET", "/server/ping"),
    ],
)
def test_reads_allowed(method, path):
    assert is_allowed(method, path) is True


@pytest.mark.parametrize(
    "method,path",
    [
        ("DELETE", "/assets/abc-123"),
        ("PUT", "/assets/abc-123"),
        ("PATCH", "/assets"),
        ("POST", "/assets"),                 # upload
        ("DELETE", "/people/abc-123"),
        ("PUT", "/people/abc-123"),
        ("POST", "/albums"),
        ("DELETE", "/api/assets/abc-123"),
        ("POST", "/search/metadata/../../assets"),  # traversal-ish junk
        ("GET", "/admin/users"),
    ],
)
def test_writes_and_unknowns_rejected(method, path):
    assert is_allowed(method, path) is False


async def test_request_blocks_mutation_before_network(settings):
    # A transport that would explode if a request actually went out — proving the
    # guard rejects *before* any network call.
    def boom(request):  # pragma: no cover - must never be reached
        raise AssertionError(f"request escaped the allow-list: {request.method} {request.url}")

    transport = httpx.MockTransport(boom)
    http = httpx.AsyncClient(base_url=settings.immich_api_url_clean, transport=transport)
    client = ImmichClient(settings, client=http)

    with pytest.raises(DisallowedEndpointError):
        await client._request("DELETE", "/assets/abc-123")

    await client.aclose()


async def test_allowed_request_passes_through(settings):
    def handler(request):
        assert request.headers["x-api-key"] == "test-key"
        return httpx.Response(200, json={"people": [{"id": "1", "name": "Ben"}]})

    transport = httpx.MockTransport(handler)
    http = httpx.AsyncClient(base_url=settings.immich_api_url_clean, transport=transport)
    client = ImmichClient(settings, client=http)

    people = await client.get_people()
    assert people == [{"id": "1", "name": "Ben"}]
    await client.aclose()
