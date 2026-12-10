from app.agent.llm import LLMClient
from app.config import Settings


def test_gemini_is_selected_without_creating_a_client():
    settings = Settings(
        gemini_api_key="test-key",
        gemini_model="gemini-2.5-flash-lite",
        anthropic_api_key="should-not-be-used",
    )
    client = LLMClient(settings)
    assert client.configured
    assert client.provider == "gemini"
    assert client.model == "gemini-2.5-flash-lite"
    assert client._client is None


def test_anthropic_is_the_fallback_when_gemini_is_unset():
    settings = Settings(gemini_api_key="", anthropic_api_key="test-key", anthropic_model="claude-sonnet-4-5")
    client = LLMClient(settings)
    assert client.provider == "anthropic"
    assert client._client is None
