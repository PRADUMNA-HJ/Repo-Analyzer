"""Abstract base adapter for language-specific architecture extraction."""
from abc import ABC, abstractmethod
from app.architecture.graph_models import ExtractedFileInfo


class BaseArchitectureAdapter(ABC):
    """Interface for extracting structural symbols and relationships from source files."""

    language: str = "Unknown"

    @abstractmethod
    def supports(self, file_path: str) -> bool:
        raise NotImplementedError

    @abstractmethod
    def extract(self, file_path: str, content: str) -> ExtractedFileInfo:
        raise NotImplementedError
