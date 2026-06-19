import pytest

from app.config import Settings


@pytest.fixture
def settings() -> Settings:
    return Settings(
        ollama_base_url="http://ollama-test:11434",
        ollama_model="qwen2.5:7b",
        immich_api_url="http://immich-test:2283/api",
        immich_api_key="test-key",
        immich_public_url="http://immich.local:2283",
        agent_min_confidence=0.45,
        agent_hemisphere="northern",
    )
