"""Maintainability and code structure static detection rules."""
import ast
import hashlib
from typing import Dict, List, Tuple
from app.analysis.findings.base_rule import AnalysisRule
from app.analysis.findings.finding_models import (
    Confidence,
    FindingCandidate,
    RuleContext,
    Severity,
)
from app.analysis.findings.redaction import build_safe_excerpt


def _python_complexity(node: ast.AST) -> int:
    score = 1
    for child in ast.walk(node):
        if isinstance(child, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.IfExp)):
            score += 1
        elif isinstance(child, ast.Try):
            score += len(child.handlers)
        elif isinstance(child, ast.BoolOp):
            score += max(0, len(child.values) - 1)
    return score


def _max_nesting_depth(node: ast.AST, depth: int = 0) -> int:
    nesting_types = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith, ast.Try)
    best = depth
    for child in ast.iter_child_nodes(node):
        next_depth = depth + 1 if isinstance(child, nesting_types) else depth
        sub = _max_nesting_depth(child, next_depth)
        if sub > best:
            best = sub
    return best


class LongFunctionRule(AnalysisRule):
    rule_id = "MAINT-001"
    title = "Excessively Long Function"
    description = "Flags Python functions exceeding 60 source lines, which can reduce readability and testability."
    category = "maintainability"
    pillar = "code-quality"
    default_severity = Severity.MEDIUM
    default_confidence = Confidence.HIGH

    def supports(self, context: RuleContext) -> bool:
        return context.has_python_files()

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        findings: List[FindingCandidate] = []
        for path, content in context.file_contents.items():
            if not path.lower().endswith(".py"):
                continue
            try:
                tree = ast.parse(content, filename=path)
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    end_ln = getattr(node, "end_lineno", node.lineno)
                    length = end_ln - node.lineno + 1
                    if length > 60:
                        findings.append(FindingCandidate(
                            rule_id=self.rule_id,
                            title=f"Long Function '{node.name}' ({length} lines)",
                            description=f"Function '{node.name}' spans {length} lines, exceeding the 60-line maintainability threshold.",
                            category=self.category,
                            pillar=self.pillar,
                            severity=Severity.HIGH if length > 120 else Severity.MEDIUM,
                            confidence=Confidence.HIGH,
                            file_path=path,
                            start_line=node.lineno,
                            end_line=end_ln,
                            symbol_name=node.name,
                            signature=f"long_fn:{node.name}",
                            evidence_summary=f"AST measured '{node.name}' spanning lines {node.lineno}–{end_ln} ({length} lines).",
                            redacted_excerpt=build_safe_excerpt(content, node.lineno, node.lineno + 3, context_lines=0),
                            recommendation="Decompose the function into smaller, focused helper routines.",
                            remediation_guidance="Identify distinct logical phases inside the function and extract cohesive helpers with clear signatures and unit tests.",
                            metadata={"line_count": length},
                        ))
        return findings


class LargeClassRule(AnalysisRule):
    rule_id = "MAINT-002"
    title = "Large Class Definition"
    description = "Flags classes with more than 250 lines or more than 15 methods, indicating possible God-object tendencies."
    category = "maintainability"
    pillar = "code-quality"
    default_severity = Severity.MEDIUM
    default_confidence = Confidence.HIGH

    def supports(self, context: RuleContext) -> bool:
        return context.has_python_files()

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        findings: List[FindingCandidate] = []
        for path, content in context.file_contents.items():
            if not path.lower().endswith(".py"):
                continue
            try:
                tree = ast.parse(content, filename=path)
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    end_ln = getattr(node, "end_lineno", node.lineno)
                    length = end_ln - node.lineno + 1
                    method_count = sum(
                        1 for item in node.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                    )
                    if length > 250 or method_count > 15:
                        findings.append(FindingCandidate(
                            rule_id=self.rule_id,
                            title=f"Large Class '{node.name}' ({length} lines, {method_count} methods)",
                            description=f"Class '{node.name}' may hold too many responsibilities, increasing coupling and change risk.",
                            category=self.category,
                            pillar=self.pillar,
                            severity=Severity.MEDIUM,
                            confidence=Confidence.HIGH,
                            file_path=path,
                            start_line=node.lineno,
                            end_line=end_ln,
                            symbol_name=node.name,
                            signature=f"large_class:{node.name}",
                            evidence_summary=f"AST measured class '{node.name}' at {length} lines with {method_count} direct methods.",
                            redacted_excerpt=build_safe_excerpt(content, node.lineno, node.lineno + 2, context_lines=0),
                            recommendation="Split responsibilities across smaller collaborating services or mixins.",
                            remediation_guidance="Apply the Single Responsibility Principle by extracting cohesive method groups into dedicated classes or modules.",
                            metadata={"line_count": length, "method_count": method_count},
                        ))
        return findings


class HighComplexityRule(AnalysisRule):
    rule_id = "MAINT-003"
    title = "High Cyclomatic Complexity"
    description = "Flags functions with cyclomatic complexity above 10, making branching paths harder to reason about and test."
    category = "maintainability"
    pillar = "code-quality"
    default_severity = Severity.MEDIUM
    default_confidence = Confidence.HIGH

    def supports(self, context: RuleContext) -> bool:
        return context.has_python_files()

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        findings: List[FindingCandidate] = []
        for path, content in context.file_contents.items():
            if not path.lower().endswith(".py"):
                continue
            try:
                tree = ast.parse(content, filename=path)
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    comp = _python_complexity(node)
                    if comp > 10:
                        findings.append(FindingCandidate(
                            rule_id=self.rule_id,
                            title=f"High Cyclomatic Complexity in '{node.name}' (CC={comp})",
                            description=f"Function '{node.name}' has an estimated cyclomatic complexity of {comp} (threshold: 10).",
                            category=self.category,
                            pillar=self.pillar,
                            severity=Severity.HIGH if comp >= 18 else Severity.MEDIUM,
                            confidence=Confidence.HIGH,
                            file_path=path,
                            start_line=node.lineno,
                            end_line=getattr(node, "end_lineno", node.lineno),
                            symbol_name=node.name,
                            signature=f"high_cc:{node.name}",
                            evidence_summary=f"Static AST counted {comp} branching paths in '{node.name}' starting at line {node.lineno}.",
                            redacted_excerpt=build_safe_excerpt(content, node.lineno, node.lineno + 3, context_lines=0),
                            recommendation="Simplify conditional logic using early returns, polymorphism, or lookup tables.",
                            remediation_guidance="Extract nested decision blocks into named predicate/helper functions and cover each branch with targeted unit tests.",
                            metadata={"cyclomatic_complexity": comp},
                        ))
        return findings


class ExcessiveNestingRule(AnalysisRule):
    rule_id = "MAINT-004"
    title = "Excessive Control-Flow Nesting"
    description = "Detects functions whose nested conditional/loop blocks exceed 4 levels deep."
    category = "maintainability"
    pillar = "code-quality"
    default_severity = Severity.LOW
    default_confidence = Confidence.HIGH

    def supports(self, context: RuleContext) -> bool:
        return context.has_python_files()

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        findings: List[FindingCandidate] = []
        for path, content in context.file_contents.items():
            if not path.lower().endswith(".py"):
                continue
            try:
                tree = ast.parse(content, filename=path)
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    depth = _max_nesting_depth(node)
                    if depth >= 5:
                        findings.append(FindingCandidate(
                            rule_id=self.rule_id,
                            title=f"Deep Nesting in '{node.name}' (depth={depth})",
                            description=f"Control-flow blocks inside '{node.name}' reach nesting depth {depth}, reducing readability.",
                            category=self.category,
                            pillar=self.pillar,
                            severity=Severity.MEDIUM if depth >= 7 else Severity.LOW,
                            confidence=Confidence.HIGH,
                            file_path=path,
                            start_line=node.lineno,
                            end_line=getattr(node, "end_lineno", node.lineno),
                            symbol_name=node.name,
                            signature=f"deep_nest:{node.name}",
                            evidence_summary=f"AST detected maximum control-flow nesting depth of {depth} inside '{node.name}'.",
                            redacted_excerpt=build_safe_excerpt(content, node.lineno, node.lineno + 3, context_lines=0),
                            recommendation="Use guard clauses and early returns to flatten deeply nested blocks.",
                            remediation_guidance="Invert negative conditions to exit early and move inner loops into helper functions.",
                            metadata={"nesting_depth": depth},
                        ))
        return findings


class LargeFileRule(AnalysisRule):
    rule_id = "MAINT-005"
    title = "Oversized Source File"
    description = "Flags individual source files exceeding 400 non-empty lines, suggesting excessive bundled responsibilities."
    category = "code_structure"
    pillar = "code-quality"
    default_severity = Severity.LOW
    default_confidence = Confidence.HIGH

    def supports(self, context: RuleContext) -> bool:
        return bool(context.file_contents)

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        findings: List[FindingCandidate] = []
        for path, content in context.file_contents.items():
            if any(seg in path.lower() for seg in ("test", "demo_data", "migration")):
                continue
            loc = sum(1 for ln in content.splitlines() if ln.strip())
            if loc > 400:
                findings.append(FindingCandidate(
                    rule_id=self.rule_id,
                    title=f"Large Source File ({loc} LOC)",
                    description=f"'{path}' contains {loc} non-empty lines, which may indicate mixed concerns.",
                    category=self.category,
                    pillar=self.pillar,
                    severity=Severity.MEDIUM if loc > 700 else Severity.LOW,
                    confidence=Confidence.HIGH,
                    file_path=path,
                    start_line=1,
                    end_line=min(loc, 50),
                    symbol_name=path.split("/")[-1],
                    signature="large_file",
                    evidence_summary=f"File '{path}' contains {loc} non-empty lines (threshold: 400).",
                    recommendation="Modularize the file into smaller, focused domain modules.",
                    remediation_guidance="Group related types, helpers, and handlers into separate files within a cohesive package directory.",
                    metadata={"loc": loc},
                ))
        return findings


class DuplicateCodeBlockRule(AnalysisRule):
    rule_id = "MAINT-006"
    title = "Potential Duplicate Code Block"
    description = "Uses conservative normalized line-window hashing to spot repeated non-trivial code blocks across inspected files."
    category = "maintainability"
    pillar = "code-quality"
    default_severity = Severity.LOW
    default_confidence = Confidence.LOW

    WINDOW_SIZE = 7

    def supports(self, context: RuleContext) -> bool:
        return len(context.file_contents) >= 2

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        occurrences: Dict[str, List[Tuple[str, int]]] = {}
        for path, content in context.file_contents.items():
            if any(seg in path.lower() for seg in ("test", "migration", "__init__")):
                continue
            norm_lines: List[Tuple[str, int]] = []
            for idx, raw in enumerate(content.splitlines(), start=1):
                s = raw.strip()
                if len(s) >= 8 and not s.startswith(("#", "//", "/*", "*", "import ", "from ")):
                    norm_lines.append((s, idx))
            if len(norm_lines) < self.WINDOW_SIZE:
                continue
            for i in range(0, len(norm_lines) - self.WINDOW_SIZE + 1):
                chunk = "\n".join(x[0] for x in norm_lines[i:i + self.WINDOW_SIZE])
                digest = hashlib.md5(chunk.encode("utf-8")).hexdigest()[:12]
                occurrences.setdefault(digest, []).append((path, norm_lines[i][1]))

        findings: List[FindingCandidate] = []
        reported_pairs = set()
        for digest, locs in occurrences.items():
            distinct_files = {p for p, _ in locs}
            if len(distinct_files) >= 2:
                first_path, first_line = locs[0]
                other_path, other_line = next((p, l) for p, l in locs[1:] if p != first_path)
                pair_key = tuple(sorted([first_path, other_path]))
                if pair_key in reported_pairs:
                    continue
                reported_pairs.add(pair_key)
                findings.append(FindingCandidate(
                    rule_id=self.rule_id,
                    title="Repeated Multi-Line Code Block Across Files",
                    description=f"A {self.WINDOW_SIZE}-line normalized code sequence appears in both '{first_path}' and '{other_path}'.",
                    category=self.category,
                    pillar=self.pillar,
                    severity=Severity.LOW,
                    confidence=Confidence.LOW,
                    file_path=first_path,
                    start_line=first_line,
                    end_line=first_line + self.WINDOW_SIZE - 1,
                    symbol_name="duplicate_block",
                    signature=f"dup:{digest}",
                    evidence_summary=f"Matching {self.WINDOW_SIZE}-line block detected at {first_path}:{first_line} and {other_path}:{other_line}.",
                    redacted_excerpt=build_safe_excerpt(context.file_contents[first_path], first_line, first_line + 4, context_lines=0),
                    recommendation="Consider extracting the shared logic into a reusable helper function or utility module.",
                    remediation_guidance="Inspect both occurrences; if they express the same invariant, factor them into a common helper with unit tests.",
                    metadata={"matched_file": other_path, "matched_line": other_line},
                ))
                if len(findings) >= 5:
                    break
        return findings
