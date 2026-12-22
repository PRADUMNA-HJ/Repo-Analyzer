"""Testing and CI verification static detection rules."""
import os
import re
from typing import List
from app.analysis.findings.base_rule import AnalysisRule
from app.analysis.findings.finding_models import (
    Confidence,
    FindingCandidate,
    RuleContext,
    Severity,
)


def _is_test_path(path: str) -> bool:
    p = path.replace("\\", "/").lower()
    base = os.path.basename(p)
    return (
        "/test/" in f"/{p}"
        or "/tests/" in f"/{p}"
        or "__tests__" in p
        or base.startswith("test_")
        or "_test." in base
        or ".test." in base
        or ".spec." in base
    )


class MissingTestSuiteRule(AnalysisRule):
    rule_id = "TEST-001"
    title = "No Automated Test Directory or Test Files Detected"
    description = "Checks whether the repository contains recognizable automated test directories or test source files."
    category = "testing"
    pillar = "testing"
    default_severity = Severity.HIGH
    default_confidence = Confidence.HIGH

    def supports(self, context: RuleContext) -> bool:
        return bool(context.tree_paths)

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        has_tests = any(_is_test_path(p) for p in context.tree_paths)
        if has_tests:
            return []
        return [FindingCandidate(
            rule_id=self.rule_id,
            title=self.title,
            description="No files matching common test directory or naming conventions (tests/, test_*.py, *.test.*, *.spec.*) were found in the repository tree.",
            category=self.category,
            pillar=self.pillar,
            severity=Severity.HIGH,
            confidence=Confidence.HIGH,
            file_path=None,
            symbol_name="test_suite",
            signature="missing_tests",
            evidence_summary=f"Inspected {len(context.tree_paths)} repository paths; 0 matched automated test conventions.",
            recommendation="Add automated unit and integration tests for core application workflows.",
            remediation_guidance="Create a dedicated tests/ directory with framework-appropriate suites (e.g., pytest, vitest, junit, go test) covering core happy paths and error edges.",
        )]


class EmptyTestFileRule(AnalysisRule):
    rule_id = "TEST-002"
    title = "Test File Lacks Meaningful Assertions"
    description = "Flags inspected test files that contain no recognizable assertion or expectation calls."
    category = "testing"
    pillar = "testing"
    default_severity = Severity.MEDIUM
    default_confidence = Confidence.MEDIUM

    _ASSERT_RE = re.compile(r"\b(assert|expect|should|assertEqual|assertTrue|assertRaises|t\.Error|t\.Fatal)\b")

    def supports(self, context: RuleContext) -> bool:
        return any(_is_test_path(p) for p in context.file_contents)

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        findings: List[FindingCandidate] = []
        for path, content in context.file_contents.items():
            if not _is_test_path(path):
                continue
            if "conftest" in path.lower() or "setup." in path.lower() or "__init__" in path.lower():
                continue
            if not self._ASSERT_RE.search(content):
                findings.append(FindingCandidate(
                    rule_id=self.rule_id,
                    title=f"No Assertions Found in Test File",
                    description=f"Test file '{path}' does not contain recognizable assert/expect statements.",
                    category=self.category,
                    pillar=self.pillar,
                    severity=Severity.MEDIUM,
                    confidence=Confidence.MEDIUM,
                    file_path=path,
                    start_line=1,
                    end_line=1,
                    symbol_name=os.path.basename(path),
                    signature="empty_test_assertions",
                    evidence_summary=f"Scanned '{path}' statically; zero assertion keywords matched.",
                    recommendation="Add explicit assertions verifying expected outputs and error handling.",
                    remediation_guidance="Ensure every test case verifies concrete behavior with assert/expect statements rather than only invoking code.",
                ))
        return findings


class UntestedCoreModuleRule(AnalysisRule):
    rule_id = "TEST-003"
    title = "Core Module Without Corresponding Test File"
    description = "Heuristically flags service/controller modules when no test file references the module name."
    category = "testing"
    pillar = "testing"
    default_severity = Severity.LOW
    default_confidence = Confidence.LOW

    def supports(self, context: RuleContext) -> bool:
        return any(_is_test_path(p) for p in context.tree_paths) and bool(context.tree_paths)

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        test_names = " ".join(p.lower() for p in context.tree_paths if _is_test_path(p))
        findings: List[FindingCandidate] = []
        for p in context.tree_paths:
            norm = p.replace("\\", "/").lower()
            if _is_test_path(norm) or "__init__" in norm:
                continue
            if not any(seg in norm for seg in ("/services/", "/controllers/", "/utils/")):
                continue
            if not norm.endswith((".py", ".ts", ".js", ".go", ".java")):
                continue
            stem = os.path.splitext(os.path.basename(norm))[0]
            if len(stem) < 4:
                continue
            if stem not in test_names:
                findings.append(FindingCandidate(
                    rule_id=self.rule_id,
                    title=f"No Matching Test File for '{stem}'",
                    description=f"Module '{p}' has no test file matching its stem name '{stem}' in the repository tree. Coverage could not be verified statically.",
                    category=self.category,
                    pillar=self.pillar,
                    severity=Severity.LOW,
                    confidence=Confidence.LOW,
                    file_path=p,
                    symbol_name=stem,
                    signature=f"untested_module:{stem}",
                    evidence_summary=f"No test path contained '{stem}'. Note: it may still be exercised indirectly by integration tests.",
                    recommendation=f"Consider adding focused unit tests for '{stem}'.",
                    remediation_guidance=f"Create a dedicated test file (e.g., test_{stem}.py or {stem}.test.ts) covering edge cases and failure modes.",
                ))
                if len(findings) >= 5:
                    break
        return findings


class MissingCiWorkflowRule(AnalysisRule):
    rule_id = "TEST-004"
    title = "No Continuous Integration (CI) Workflow Detected"
    description = "Checks for automated CI pipelines under .github/workflows or equivalent configuration files."
    category = "testing"
    pillar = "testing"
    default_severity = Severity.LOW
    default_confidence = Confidence.HIGH

    def supports(self, context: RuleContext) -> bool:
        return bool(context.tree_paths)

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        ci_markers = (".github/workflows/", ".gitlab-ci.yml", ".circleci/config.yml", "jenkinsfile", ".travis.yml")
        if any(any(m in p.lower() for m in ci_markers) for p in context.tree_paths):
            return []
        return [FindingCandidate(
            rule_id=self.rule_id,
            title=self.title,
            description="No CI workflow configuration was detected to automatically execute checks or tests on commits.",
            category=self.category,
            pillar=self.pillar,
            severity=Severity.LOW,
            confidence=Confidence.HIGH,
            symbol_name="ci_workflow",
            signature="missing_ci",
            evidence_summary=f"Checked {len(context.tree_paths)} paths for GitHub Actions, GitLab CI, CircleCI, or Jenkins configuration; none found.",
            recommendation="Add a lightweight CI workflow to run linting, builds, and automated tests on every push.",
            remediation_guidance="Create .github/workflows/ci.yml running test suites and build validation on pull requests.",
        )]
