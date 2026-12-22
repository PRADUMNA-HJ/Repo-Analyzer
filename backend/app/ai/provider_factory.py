"""Factory returning the configured LLM provider without hard-coupling business logic."""
from typing import Optional
from app.ai.base_provider import LLMProvider
from app.ai.providers.gemini_provider import GeminiProvider
from app.ai.providers.openai_provider import OpenAIProvider
from app.core.config import settings


def get_llm_provider(provider_name: Optional[str] = None) -> LLMProvider:
    name = (provider_name or settings.AI_PROVIDER or "gemini").lower().strip()
    if name == "openai":
        return OpenAIProvider()
    return GeminiProvider()
