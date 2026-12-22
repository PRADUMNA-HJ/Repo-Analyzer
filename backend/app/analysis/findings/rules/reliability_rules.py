"""Reliability and exception-handling static detection rules."""
import ast
from typing import List
from app.analysis.findings.base_rule import AnalysisRule
from app.analysis.findings.finding_models import (
    Confidence,
    FindingCandidate,
    RuleContext,
    Severity,
)
from app.analysis.findings.redaction import build_safe_excerpt


class BroadExceptionSwallowRule(AnalysisRule):
    rule_id = "REL-001"
    title = "Silent or Bare Exception Handler"
    description = "Detects bare 'except:' clauses or handlers that silently swallow errors with 'pass', obscuring runtime failures."
    category = "reliability"
    pillar = "testing"
    default_severity = Severity.MEDIUM
    default_confidence = Confidence.HIGH

    def supports(self, context: RuleContext) -> bool:
        return context.has_python_files()

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        findings: List[FindingCandidate] = []
        for path, content in context.file_contents.items():
            if not path.lower().endswith(".py") or "test" in path.lower():
                continue
            try:
                tree = ast.parse(content, filename=path)
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.ExceptHandler):
                    is_bare = node.type is None
                    is_broad_pass = (
                        isinstance(node.type, ast.Name)
                        and node.type.id in ("Exception", "BaseException")
                        and len(node.body) == 1
                        and isinstance(node.body[0], ast.Pass)
                    )
                    if is_bare or is_broad_pass:
                        findings.append(FindingCandidate(
                            rule_id=self.rule_id,
                            title="Bare 'except:' Clause" if is_bare else "Broad Exception Silently Ignored",
                            description="Catching all exceptions without logging or narrowing the exception type can mask bugs and interrupt graceful cancellation.",
                            category=self.category,
                            pillar=self.pillar,
                            severity=Severity.MEDIUM,
                            confidence=Confidence.HIGH,
                            file_path=path,
                            start_line=node.lineno,
                            end_line=getattr(node, "end_lineno", node.lineno),
                            symbol_name="except_handler",
                            signature=f"except:{'bare' if is_bare else 'broad_pass'}",
                            evidence_summary=f"AST detected {'bare except:' if is_bare else 'except Exception: pass'} at line {node.lineno}.",
                            redacted_excerpt=build_safe_excerpt(content, node.lineno, node.lineno + 1),
                            recommendation="Catch specific exception types and log or handle failures explicitly.",
                            remediation_guidance="Replace bare/silent handlers with targeted exception classes (e.g., ValueError, httpx.HTTPError) and record structured error context.",
                        ))
        return findings


class MissingIoErrorHandlingRule(AnalysisRule):
    rule_id = "REL-002"
    title = "Network or File I/O Without Local Exception Handling"
    description = "Heuristically flags Python modules performing HTTP/file I/O without any try/except block."
    category = "reliability"
    pillar = "testing"
    default_severity = Severity.LOW
    default_confidence = Confidence.LOW

    def supports(self, context: RuleContext) -> bool:
        return context.has_python_files()

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        findings: List[FindingCandidate] = []
        io_calls = {"open", "urlopen"}
        io_attrs = {"get", "post", "put", "delete", "request"}
        for path, content in context.file_contents.items():
            if not path.lower().endswith(".py") or "test" in path.lower():
                continue
            try:
                tree = ast.parse(content, filename=path)
            except SyntaxError:
                continue
            has_try = any(isinstance(n, (ast.Try, ast.TryStar)) for n in ast.walk(tree))
            if has_try:
                continue
            found_call = None
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    if isinstance(node.func, ast.Name) and node.func.id in io_calls:
                        found_call = (node.func.id, node.lineno)
                        break
                    if (
                        isinstance(node.func, ast.Attribute)
                        and node.func.attr in io_attrs
                        and isinstance(node.func.value, ast.Name)
                        and node.func.value.id in ("requests", "httpx", "client", "urllib")
                    ):
                        found_call = (f"{node.func.value.id}.{node.func.attr}", node.lineno)
                        break
            if found_call:
                name, ln = found_call
                findings.append(FindingCandidate(
                    rule_id=self.rule_id,
                    title=f"I/O Operation '{name}' Without Local Error Handling",
                    description=f"Module performs external I/O ('{name}') without any try/except block. Errors may propagate unhandled if callers do not wrap it.",
                    category=self.category,
                    pillar=self.pillar,
                    severity=Severity.LOW,
                    confidence=Confidence.LOW,
                    file_path=path,
                    start_line=ln,
                    end_line=ln,
                    symbol_name=name,
                    signature=f"unhandled_io:{name}",
                    evidence_summary=f"AST found '{name}' at line {ln} with no try/except block in the same module.",
                    redacted_excerpt=build_safe_excerpt(content, ln, ln),
                    recommendation="Ensure timeouts and transient I/O errors are caught cleanly either here or in a central handler.",
                    remediation_guidance="Wrap external HTTP/file operations with specific exception handlers (e.g., TimeoutException, OSError) and return clear contextual errors.",
                ))
        return findings
