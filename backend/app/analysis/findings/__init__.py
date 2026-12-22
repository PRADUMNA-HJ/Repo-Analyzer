"""Evidence-backed static findings engine."""
from app.analysis.findings.finding_models import (
    Confidence,
    FindingCandidate,
    FindingStatus,
    RuleContext,
    Severity,
)
from app.analysis.findings.registry import RuleRegistry, default_registry
from app.analysis.findings.fingerprint import compute_finding_fingerprint
from app.analysis.findings.redaction import redact_secrets, build_safe_excerpt
from app.analysis.findings.scoring_integration import compute_pillar_deductions, summarize_findings

__all__ = [
    "Severity",
    "Confidence",
    "FindingStatus",
    "FindingCandidate",
    "RuleContext",
    "RuleRegistry",
    "default_registry",
    "compute_finding_fingerprint",
    "redact_secrets",
    "build_safe_excerpt",
    "compute_pillar_deductions",
    "summarize_findings",
]
