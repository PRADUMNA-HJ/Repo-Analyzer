"""Provider-independent LLM interface for RepoScope's AI Repository Mentor."""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Dict, List, Optional


@dataclass
class ProviderConfig:
    model: str = ""
    temperature: float = 0.2
    max_output_tokens: int = 1200
    timeout_seconds: float = 30.0


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str
    usage: Dict[str, Any] = field(default_factory=dict)


class ProviderNotConfiguredError(Exception):
    """Raised when an AI provider has no API key configured."""
    pass


class ProviderRequestError(Exception):
    """Raised when an upstream AI provider returns an error or times out."""
    def __init__(self, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class LLMProvider(ABC):
    """Abstract base interface enabling interchangeable LLM backends."""

    provider_name: str = "base"

    @abstractmethod
    def is_configured(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    async def generate_response(
        self,
        system_prompt: str,
        messages: List[Dict[str, str]],
        configuration: Optional[ProviderConfig] = None,
    ) -> LLMResult:
        raise NotImplementedError

    @abstractmethod
    async def stream_response(
        self,
        system_prompt: str,
        messages: List[Dict[str, str]],
        configuration: Optional[ProviderConfig] = None,
    ) -> AsyncIterator[str]:
        raise NotImplementedError

    @abstractmethod
    async def health_check(self) -> Dict[str, Any]:
        raise NotImplementedError
