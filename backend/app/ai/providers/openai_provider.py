"""Optional OpenAI-compatible Chat Completions provider."""
import json
from typing import Any, AsyncIterator, Dict, List, Optional
import httpx

from app.ai.base_provider import (
    LLMProvider,
    LLMResult,
    ProviderConfig,
    ProviderNotConfiguredError,
    ProviderRequestError,
)
from app.core.config import settings

DEFAULT_OPENAI_MODEL = "gpt-4o-mini"


class OpenAIProvider(LLMProvider):
    provider_name = "openai"

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None) -> None:
        self.api_key = (api_key if api_key is not None else settings.OPENAI_API_KEY) or ""
        self.model = (model or settings.AI_MODEL or DEFAULT_OPENAI_MODEL).strip()

    def is_configured(self) -> bool:
        return bool(self.api_key.strip())

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key.strip()}",
            "Content-Type": "application/json",
        }

    async def generate_response(
        self,
        system_prompt: str,
        messages: List[Dict[str, str]],
        configuration: Optional[ProviderConfig] = None,
    ) -> LLMResult:
        if not self.is_configured():
            raise ProviderNotConfiguredError("OPENAI_API_KEY is not configured on the backend.")

        cfg = configuration or ProviderConfig(model=self.model, timeout_seconds=settings.AI_REQUEST_TIMEOUT)
        model = cfg.model or self.model
        payload = {
            "model": model,
            "messages": [{"role": "system", "content": system_prompt}, *messages],
            "temperature": cfg.temperature,
            "max_tokens": cfg.max_output_tokens,
        }
        try:
            async with httpx.AsyncClient(timeout=cfg.timeout_seconds) as client:
                res = await client.post("https://api.openai.com/v1/chat/completions", headers=self._headers(), json=payload)
        except httpx.TimeoutException:
            raise ProviderRequestError("OpenAI request timed out.", status_code=504)
        except httpx.RequestError:
            raise ProviderRequestError("Unable to reach OpenAI API.", status_code=502)

        if res.status_code == 429:
            raise ProviderRequestError("OpenAI API rate limit exceeded.", status_code=429)
        if res.status_code >= 400:
            raise ProviderRequestError(f"OpenAI API returned status {res.status_code}.", status_code=res.status_code)

        data = res.json()
        text = ((data.get("choices") or [{}])[0].get("message", {}) or {}).get("content", "").strip()
        if not text:
            raise ProviderRequestError("OpenAI returned an empty response.", status_code=502)
        return LLMResult(text=text, provider=self.provider_name, model=model, usage=data.get("usage", {}))

    async def stream_response(
        self,
        system_prompt: str,
        messages: List[Dict[str, str]],
        configuration: Optional[ProviderConfig] = None,
    ) -> AsyncIterator[str]:
        if not self.is_configured():
            raise ProviderNotConfiguredError("OPENAI_API_KEY is not configured on the backend.")

        cfg = configuration or ProviderConfig(model=self.model, timeout_seconds=settings.AI_REQUEST_TIMEOUT)
        model = cfg.model or self.model
        payload = {
            "model": model,
            "messages": [{"role": "system", "content": system_prompt}, *messages],
            "temperature": cfg.temperature,
            "max_tokens": cfg.max_output_tokens,
            "stream": True,
        }
        try:
            async with httpx.AsyncClient(timeout=cfg.timeout_seconds) as client:
                async with client.stream(
                    "POST", "https://api.openai.com/v1/chat/completions", headers=self._headers(), json=payload
                ) as res:
                    if res.status_code == 429:
                        raise ProviderRequestError("OpenAI API rate limit exceeded.", status_code=429)
                    if res.status_code >= 400:
                        raise ProviderRequestError(f"OpenAI streaming error ({res.status_code}).", status_code=res.status_code)
                    async for line in res.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        raw = line[5:].strip()
                        if not raw or raw == "[DONE]":
                            continue
                        try:
                            chunk = json.loads(raw)
                            delta = ((chunk.get("choices") or [{}])[0].get("delta", {}) or {}).get("content", "")
                            if delta:
                                yield delta
                        except json.JSONDecodeError:
                            continue
        except httpx.TimeoutException:
            raise ProviderRequestError("OpenAI streaming request timed out.", status_code=504)
        except httpx.RequestError:
            raise ProviderRequestError("Network error while streaming from OpenAI.", status_code=502)

    async def health_check(self) -> Dict[str, Any]:
        return {
            "provider": self.provider_name,
            "model": self.model,
            "configured": self.is_configured(),
        }
