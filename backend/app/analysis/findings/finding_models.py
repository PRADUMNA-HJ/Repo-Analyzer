"""Domain models, enums, and analysis context for the findings engine."""
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class Severity(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    INFO = "INFO"


class Confidence(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class FindingStatus(str, Enum):
    OPEN = "OPEN"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    RESOLVED = "RESOLVED"
    ACCEPTED_RISK = "ACCEPTED_RISK"


@dataclass
class FindingCandidate:
    """Structured finding emitted by a deterministic AnalysisRule."""

    rule_id: str
    title: str
    description: str
    category: str
    pillar: str
    severity: Severity
    confidence: Confidence
    evidence_summary: str
    recommendation: str
    remediation_guidance: str
    file_path: Optional[str] = None
    start_line: Optional[int] = None
    end_line: Optional[int] = None
    symbol_name: Optional[str] = None
    signature: Optional[str] = None
    redacted_excerpt: Optional[str] = None
    repository_name: Optional[str] = None
    fingerprint: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RuleContext:
    """Immutable snapshot of inspected repository data passed to rules."""

    repository_name: str
    tree_paths: List[str]
    file_contents: Dict[str, str] = field(default_factory=dict)
    manifest_contents: Dict[str, str] = field(default_factory=dict)
    readme_content: Optional[str] = None
    analyzer_results: List[Any] = field(default_factory=list)
    tech_categories: List[Any] = field(default_factory=list)
    commits_data: List[Dict[str, Any]] = field(default_factory=list)
    repo_data: Dict[str, Any] = field(default_factory=dict)
    doc_data: Dict[str, Any] = field(default_factory=dict)
    architecture_graph: Optional[Dict[str, Any]] = None
    unparseable_files: List[str] = field(default_factory=list)

    def has_python_files(self) -> bool:
        return any(p.lower().endswith(".py") for p in self.file_contents)

    def has_js_ts_files(self) -> bool:
        return any(
            p.lower().endswith((".js", ".jsx", ".ts", ".tsx"))
            for p in self.file_contents
        )
