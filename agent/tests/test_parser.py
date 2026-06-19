import httpx
import pytest
import respx

from app.parser import ParseError, QueryParser


def _ollama_reply(content: str) -> httpx.Response:
    return httpx.Response(200, json={"message": {"role": "assistant", "content": content}})


@respx.mock
async def test_parses_clean_json(settings):
    respx.post("http://ollama-test:11434/api/chat").mock(
        return_value=_ollama_reply(
            '{"people":["ben"],"date_phrase":"last summer",'
            '"semantic_query":"beach","location":null,"confidence":0.92}'
        )
    )
    parser = QueryParser(settings)
    intent = await parser.parse("photos of ben at the beach last summer")
    assert intent.people == ["ben"]
    assert intent.date_phrase == "last summer"
    assert intent.semantic_query == "beach"
    assert intent.confidence == pytest.approx(0.92)
    await parser.aclose()


@respx.mock
async def test_strips_surrounding_prose(settings):
    respx.post("http://ollama-test:11434/api/chat").mock(
        return_value=_ollama_reply(
            'Sure! Here you go:\n'
            '{"people":[],"date_phrase":"June 2024","semantic_query":null,'
            '"location":null,"confidence":0.9} hope that helps'
        )
    )
    parser = QueryParser(settings)
    intent = await parser.parse("find pictures from June 2024")
    assert intent.date_phrase == "June 2024"
    assert intent.people == []
    await parser.aclose()


@respx.mock
async def test_lowercases_people(settings):
    respx.post("http://ollama-test:11434/api/chat").mock(
        return_value=_ollama_reply(
            '{"people":["Ben","SARAH"],"date_phrase":null,"semantic_query":null,'
            '"location":null,"confidence":0.8}'
        )
    )
    parser = QueryParser(settings)
    intent = await parser.parse("ben and sarah")
    assert intent.people == ["ben", "sarah"]
    await parser.aclose()


@respx.mock
async def test_non_json_raises_parse_error(settings):
    respx.post("http://ollama-test:11434/api/chat").mock(
        return_value=_ollama_reply("I am not going to give you JSON today")
    )
    parser = QueryParser(settings)
    with pytest.raises(ParseError):
        await parser.parse("???")
    await parser.aclose()
