"""Abstract base interface for deterministic static analysis rules."""
from abc import ABC, abstractmethod
from typing import Dict, List
from app.analysis.findings.finding_models import (
    Confidence,
    FindingCandidate,
    RuleContext,
    Severity,
)


class AnalysisRule(ABC):
    """Base class for all RepoScope finding detection rules."""

    rule_id: str = "BASE-000"
    title: str = "Base Rule"
    description: str = ""
    category: str = "general"
    pillar: str = "code-quality"
    default_severity: Severity = Severity.INFO
    default_confidence: Confidence = Confidence.MEDIUM

    @abstractmethod
    def supports(self, context: RuleContext) -> bool:
        """Return True if this rule applies to the repository context."""
        raise NotImplementedError

    @abstractmethod
    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        """Run deterministic static checks and return structured findings."""
        raise NotImplementedError

    def to_metadata(self, ruleset_version: str = "1.0.0") -> Dict[str, str]:
        return {
            "rule_id": self.rule_id,
            "title": self.title,
            "description": self.description,
            "category": self.category,
            "pillar": self.pillar,
            "default_severity": self.default_severity.value,
            "default_confidence": self.default_confidence.value,
            "ruleset_version": ruleset_version,
        }
