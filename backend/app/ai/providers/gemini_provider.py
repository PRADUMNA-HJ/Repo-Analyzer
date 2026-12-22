"""Google Gemini REST API provider with optional SSE streaming."""
import json
import logging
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

logger = logging.getLogger("reposcope.ai.gemini")

DEFAULT_GEMINI_MODEL = "gemini-2.0-flash"


class GeminiProvider(LLMProvider):
    provider_name = "gemini"

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None) -> None:
        self.api_key = (api_key if api_key is not None else settings.GEMINI_API_KEY) or ""
        self.model = (model or settings.AI_MODEL or DEFAULT_GEMINI_MODEL).strip()

    def is_configured(self) -> bool:
        return bool(self.api_key.strip())

    def _build_payload(
        self,
        system_prompt: str,
        messages: List[Dict[str, str]],
        cfg: ProviderConfig,
    ) -> Dict[str, Any]:
        contents = []
        for m in messages:
            role = "model" if m.get("role") == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": m.get("content", "")}]})
        return {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "generationConfig": {
                "temperature": cfg.temperature,
                "maxOutputTokens": cfg.max_output_tokens,
            },
        }

    async def generate_response(
        self,
        system_prompt: str,
        messages: List[Dict[str, str]],
        configuration: Optional[ProviderConfig] = None,
    ) -> LLMResult:
        if not self.is_configured():
            raise ProviderNotConfiguredError("GEMINI_API_KEY is not configured on the backend.")

        cfg = configuration or ProviderConfig(model=self.model, timeout_seconds=settings.AI_REQUEST_TIMEOUT)
        model = cfg.model or self.model
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        payload = self._build_payload(system_prompt, messages, cfg)

        try:
            async with httpx.AsyncClient(timeout=cfg.timeout_seconds) as client:
                res = await client.post(url, params={"key": self.api_key.strip()}, json=payload)
        except httpx.TimeoutException:
            raise ProviderRequestError("Gemini request timed out.", status_code=504)
        except httpx.RequestError as exc:
            logger.warning("Gemini network failure: %s", type(exc).__name__)
            raise ProviderRequestError("Unable to reach Gemini API.", status_code=502)

        if res.status_code == 429:
            raise ProviderRequestError("Gemini API rate limit or quota exceeded.", status_code=429)
        if res.status_code >= 400:
            raise ProviderRequestError(f"Gemini API returned status {res.status_code}.", status_code=res.status_code)

        data = res.json()
        candidates = data.get("candidates") or []
        text = ""
        if candidates:
            parts = candidates[0].get("content", {}).get("parts") or []
            text = "".join(p.get("text", "") for p in parts).strip()
        if not text:
            raise ProviderRequestError("Gemini returned an empty response.", status_code=502)
        return LLMResult(text=text, provider=self.provider_name, model=model, usage=data.get("usageMetadata", {}))

    async def stream_response(
        self,
        system_prompt: str,
        messages: List[Dict[str, str]],
        configuration: Optional[ProviderConfig] = None,
    ) -> AsyncIterator[str]:
        if not self.is_configured():
            raise ProviderNotConfiguredError("GEMINI_API_KEY is not configured on the backend.")

        cfg = configuration or ProviderConfig(model=self.model, timeout_seconds=settings.AI_REQUEST_TIMEOUT)
        model = cfg.model or self.model
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent"
        payload = self._build_payload(system_prompt, messages, cfg)

        try:
            async with httpx.AsyncClient(timeout=cfg.timeout_seconds) as client:
                async with client.stream(
                    "POST", url, params={"key": self.api_key.strip(), "alt": "sse"}, json=payload
                ) as res:
                    if res.status_code == 429:
                        raise ProviderRequestError("Gemini API rate limit exceeded.", status_code=429)
                    if res.status_code >= 400:
                        raise ProviderRequestError(f"Gemini streaming error ({res.status_code}).", status_code=res.status_code)
                    async for line in res.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        raw = line[5:].strip()
                        if not raw or raw == "[DONE]":
                            continue
                        try:
                            chunk = json.loads(raw)
                            parts = (chunk.get("candidates") or [{}])[0].get("content", {}).get("parts") or []
                            for p in parts:
                                txt = p.get("text", "")
                                if txt:
                                    yield txt
                        except json.JSONDecodeError:
                            continue
        except httpx.TimeoutException:
            raise ProviderRequestError("Gemini streaming request timed out.", status_code=504)
        except httpx.RequestError:
            raise ProviderRequestError("Network error while streaming from Gemini.", status_code=502)

    async def health_check(self) -> Dict[str, Any]:
        return {
            "provider": self.provider_name,
            "model": self.model,
            "configured": self.is_configured(),
        }
