"""High-level architecture extraction orchestrator."""
from typing import Any, Dict, List
from app.architecture.adapters.base import BaseArchitectureAdapter
from app.architecture.adapters.generic_adapters import (
    CppArchitectureAdapter,
    GoArchitectureAdapter,
    JavaArchitectureAdapter,
    RustArchitectureAdapter,
)
from app.architecture.adapters.javascript_adapter import JavaScriptArchitectureAdapter
from app.architecture.adapters.python_adapter import PythonArchitectureAdapter
from app.architecture.graph_builder import GraphBuilder
from app.architecture.graph_models import ExtractedFileInfo


class ArchitectureExtractor:
    """Extracts static software architecture graphs across supported languages."""

    def __init__(self) -> None:
        self.adapters: List[BaseArchitectureAdapter] = [
            PythonArchitectureAdapter(),
            JavaScriptArchitectureAdapter(),
            JavaArchitectureAdapter(),
            GoArchitectureAdapter(),
            RustArchitectureAdapter(),
            CppArchitectureAdapter(),
        ]
        self.builder = GraphBuilder()

    def extract_file(self, file_path: str, content: str) -> ExtractedFileInfo | None:
        for adapter in self.adapters:
            if adapter.supports(file_path):
                return adapter.extract(file_path, content)
        return None

    def extract_graph(
        self,
        repository_name: str,
        tree_paths: List[str],
        file_contents: Dict[str, str],
    ) -> Dict[str, Any]:
        extracted: List[ExtractedFileInfo] = []
        for path, content in file_contents.items():
            if not content:
                continue
            info = self.extract_file(path, content)
            if info:
                extracted.append(info)
        return self.builder.build(repository_name, tree_paths, extracted)
