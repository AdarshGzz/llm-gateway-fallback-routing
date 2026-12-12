import os

from dotenv import load_dotenv

from app.providers.mock_provider import MockLLMProvider
from app.providers.openai_provider import OpenAIProvider
from app.providers.base import BaseLLMProvider

from app.providers.anthropic_provider import AnthropicProvider
from app.providers.ollama_provider import OllamaProvider

load_dotenv()


def create_provider_registry() -> dict[str, BaseLLMProvider]:

    providers: dict[str, BaseLLMProvider] = {
        "mock": MockLLMProvider()
    }

    if os.getenv("OPENAI_API_KEY"):
        providers["openai"] = OpenAIProvider()

    if os.getenv("ANTHROPIC_API_KEY"):
        providers["anthropic"] = AnthropicProvider()

    ollama_enabled = os.getenv(
        "OLLAMA_ENABLED", "false"
    ).lower() == "true"

    if ollama_enabled:
        providers["ollama"] = OllamaProvider()

    return providers