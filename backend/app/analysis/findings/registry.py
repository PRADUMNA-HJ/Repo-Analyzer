"""Central registry of all RepoScope deterministic finding rules."""
from typing import Dict, List, Optional, Set
from app.analysis.findings.base_rule import AnalysisRule
from app.analysis.findings.finding_models import FindingCandidate, RuleContext
from app.analysis.findings.fingerprint import compute_finding_fingerprint
from app.analysis.findings.redaction import redact_secrets
from app.analysis.findings.rules.architecture_rules import (
    CircularImportRule,
    ExcessiveCouplingRule,
    FlatProjectStructureRule,
)
from app.analysis.findings.rules.documentation_rules import (
    IncompleteReadmeSetupRule,
    MissingEnvTemplateRule,
    MissingReadmeRule,
    UndocumentedPublicPythonRule,
)
from app.analysis.findings.rules.maintainability_rules import (
    DuplicateCodeBlockRule,
    ExcessiveNestingRule,
    LargeClassRule,
    LargeFileRule,
    LongFunctionRule,
    HighComplexityRule,
)
from app.analysis.findings.rules.performance_rules import (
    DeeplyNestedLoopsRule,
    RepeatedExpensiveCallInLoopRule,
)
from app.analysis.findings.rules.reliability_rules import (
    BroadExceptionSwallowRule,
    MissingIoErrorHandlingRule,
)
from app.analysis.findings.rules.security_rules import (
    DangerousExecutionRule,
    HardcodedCredentialRule,
    InsecureHttpUsageRule,
    ShellInjectionRiskRule,
    UnsafeConfigDefaultsRule,
    UnsafeHtmlInjectionRule,
)
from app.analysis.findings.rules.testing_rules import (
    EmptyTestFileRule,
    MissingCiWorkflowRule,
    MissingTestSuiteRule,
    UntestedCoreModuleRule,
)
from app.core.config import settings


def build_default_rules() -> List[AnalysisRule]:
    """Instantiate all built-in rules in deterministic registration order."""
    return [
        # Security (6)
        HardcodedCredentialRule(),
        DangerousExecutionRule(),
        ShellInjectionRiskRule(),
        InsecureHttpUsageRule(),
        UnsafeHtmlInjectionRule(),
        UnsafeConfigDefaultsRule(),
        # Maintainability (6)
        LongFunctionRule(),
        LargeClassRule(),
        HighComplexityRule(),
        ExcessiveNestingRule(),
        LargeFileRule(),
        DuplicateCodeBlockRule(),
        # Testing (4)
        MissingTestSuiteRule(),
        EmptyTestFileRule(),
        UntestedCoreModuleRule(),
        MissingCiWorkflowRule(),
        # Documentation (4)
        MissingReadmeRule(),
        IncompleteReadmeSetupRule(),
        MissingEnvTemplateRule(),
        UndocumentedPublicPythonRule(),
        # Architecture (3)
        CircularImportRule(),
        ExcessiveCouplingRule(),
        FlatProjectStructureRule(),
        # Reliability (2)
        BroadExceptionSwallowRule(),
        MissingIoErrorHandlingRule(),
        # Performance (2)
        RepeatedExpensiveCallInLoopRule(),
        DeeplyNestedLoopsRule(),
    ]


class RuleRegistry:
    """Manages rule registration, filtering, execution, fingerprinting, and deduplication."""

    def __init__(self, rules: Optional[List[AnalysisRule]] = None) -> None:
        self._rules: Dict[str, AnalysisRule] = {}
        for rule in (rules if rules is not None else build_default_rules()):
            self.register(rule)

    def register(self, rule: AnalysisRule) -> None:
        if rule.rule_id in self._rules:
            raise ValueError(f"Duplicate rule_id registered: {rule.rule_id}")
        self._rules[rule.rule_id] = rule

    @property
    def rules(self) -> List[AnalysisRule]:
        return list(self._rules.values())

    def get_rule(self, rule_id: str) -> Optional[AnalysisRule]:
        return self._rules.get(rule_id)

    def export_metadata(self, ruleset_version: Optional[str] = None) -> List[Dict[str, str]]:
        version = ruleset_version or settings.RULESET_VERSION
        return [r.to_metadata(version) for r in self._rules.values()]

    def run_all(self, context: RuleContext) -> List[FindingCandidate]:
        """Execute all applicable rules, sanitize text, assign stable fingerprints, and deduplicate."""
        results: List[FindingCandidate] = []
        seen_fingerprints: Set[str] = set()

        for rule in self._rules.values():
            if not rule.supports(context):
                continue
            try:
                emitted = rule.analyze(context)
            except Exception:
                # Individual rule failures must never abort the whole analysis run.
                continue
            for finding in emitted:
                finding.repository_name = finding.repository_name or context.repository_name
                # Defense-in-depth secret redaction across every human-facing field
                finding.description = redact_secrets(finding.description) or ""
                finding.evidence_summary = redact_secrets(finding.evidence_summary) or ""
                finding.recommendation = redact_secrets(finding.recommendation) or ""
                finding.remediation_guidance = redact_secrets(finding.remediation_guidance) or ""
                finding.redacted_excerpt = redact_secrets(finding.redacted_excerpt)

                fp = compute_finding_fingerprint(
                    rule_id=finding.rule_id,
                    repository_name=finding.repository_name,
                    file_path=finding.file_path,
                    symbol_name=finding.symbol_name,
                    signature=finding.signature,
                )
                if fp in seen_fingerprints:
                    continue
                seen_fingerprints.add(fp)
                finding.fingerprint = fp
                results.append(finding)

        return results


# Default shared registry singleton
default_registry = RuleRegistry()
