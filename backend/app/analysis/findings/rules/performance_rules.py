"""Static performance anti-pattern indicator rules (never claims runtime measurements)."""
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


class RepeatedExpensiveCallInLoopRule(AnalysisRule):
    rule_id = "PERF-001"
    title = "Potential Repeated Expensive Call Inside Loop"
    description = "Statically detects calls like re.compile(), open(), or HTTP client methods inside Python loops."
    category = "performance"
    pillar = "functionality"
    default_severity = Severity.LOW
    default_confidence = Confidence.MEDIUM

    _EXPENSIVE_ATTRS = {("re", "compile"), ("requests", "get"), ("requests", "post"), ("httpx", "get"), ("httpx", "post")}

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
            reported_lines = set()
            for node in ast.walk(tree):
                if isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
                    for inner in ast.walk(node):
                        if not isinstance(inner, ast.Call) or inner.lineno in reported_lines:
                            continue
                        if isinstance(inner.func, ast.Attribute) and isinstance(inner.func.value, ast.Name):
                            pair = (inner.func.value.id, inner.func.attr)
                            if pair in self._EXPENSIVE_ATTRS:
                                reported_lines.add(inner.lineno)
                                label = f"{pair[0]}.{pair[1]}()"
                                findings.append(FindingCandidate(
                                    rule_id=self.rule_id,
                                    title=f"Potentially Expensive '{label}' Inside Loop",
                                    description=f"Static pattern shows '{label}' invoked inside a loop. Note: static analysis cannot measure actual runtime impact or loop cardinality.",
                                    category=self.category,
                                    pillar=self.pillar,
                                    severity=Severity.MEDIUM if pair[0] in ("requests", "httpx") else Severity.LOW,
                                    confidence=Confidence.MEDIUM,
                                    file_path=path,
                                    start_line=inner.lineno,
                                    end_line=inner.lineno,
                                    symbol_name=label,
                                    signature=f"loop_call:{pair[0]}_{pair[1]}",
                                    evidence_summary=f"AST detected '{label}' inside loop beginning at line {node.lineno}.",
                                    redacted_excerpt=build_safe_excerpt(content, inner.lineno, inner.lineno),
                                    recommendation="Hoist invariant work outside the loop or batch network requests concurrently where safe.",
                                    remediation_guidance="Pre-compile regexes at module scope; for HTTP requests inside loops, consider connection reuse, batching, or bounded async concurrency.",
                                ))
        return findings


class DeeplyNestedLoopsRule(AnalysisRule):
    rule_id = "PERF-002"
    title = "Deeply Nested Loop Structure (Static Indicator)"
    description = "Flags loops nested 3 or more levels deep as a static indicator to inspect algorithmic complexity."
    category = "performance"
    pillar = "functionality"
    default_severity = Severity.LOW
    default_confidence = Confidence.LOW

    def supports(self, context: RuleContext) -> bool:
        return context.has_python_files()

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        findings: List[FindingCandidate] = []

        def walk_loops(node: ast.AST, path: str, content: str, depth: int) -> None:
            for child in ast.iter_child_nodes(node):
                if isinstance(child, (ast.For, ast.AsyncFor, ast.While)):
                    nd = depth + 1
                    if nd == 3:
                        findings.append(FindingCandidate(
                            rule_id=self.rule_id,
                            title="Triple-Nested Loop Detected (Static Complexity Indicator)",
                            description="A loop nested 3 levels deep may exhibit cubic growth on large inputs. Runtime impact depends on actual input sizes and was not measured.",
                            category=self.category,
                            pillar=self.pillar,
                            severity=Severity.LOW,
                            confidence=Confidence.LOW,
                            file_path=path,
                            start_line=child.lineno,
                            end_line=getattr(child, "end_lineno", child.lineno),
                            symbol_name="nested_loop",
                            signature="triple_nested_loop",
                            evidence_summary=f"AST detected loop nesting depth >= 3 at line {child.lineno}.",
                            redacted_excerpt=build_safe_excerpt(content, child.lineno, child.lineno + 2),
                            recommendation="Evaluate whether indexing, hashing, or pre-aggregation can reduce nested iteration.",
                            remediation_guidance="Replace inner linear scans with dictionary/set lookups when input collections can grow large.",
                        ))
                    else:
                        walk_loops(child, path, content, nd)
                else:
                    walk_loops(child, path, content, depth)

        for path, content in context.file_contents.items():
            if not path.lower().endswith(".py") or "test" in path.lower():
                continue
            try:
                tree = ast.parse(content, filename=path)
            except SyntaxError:
                continue
            walk_loops(tree, path, content, 0)
        return findings
