"""Architecture and dependency structure static detection rules."""
from collections import defaultdict
from typing import Dict, List, Set
from app.analysis.findings.base_rule import AnalysisRule
from app.analysis.findings.finding_models import (
    Confidence,
    FindingCandidate,
    RuleContext,
    Severity,
)


def _find_cycles(adj: Dict[str, Set[str]]) -> List[List[str]]:
    visited: Set[str] = set()
    in_stack: Set[str] = set()
    stack: List[str] = []
    cycles: List[List[str]] = []
    seen_sigs: Set[str] = set()

    def dfs(node: str) -> None:
        if len(cycles) >= 5:
            return
        visited.add(node)
        in_stack.add(node)
        stack.append(node)
        for nxt in sorted(adj.get(node, ())):
            if nxt not in visited:
                dfs(nxt)
            elif nxt in in_stack:
                idx = stack.index(nxt)
                cycle = stack[idx:]
                sig = "->".join(sorted(cycle))
                if sig not in seen_sigs:
                    seen_sigs.add(sig)
                    cycles.append(cycle + [nxt])
        stack.pop()
        in_stack.remove(node)

    for n in sorted(adj.keys()):
        if n not in visited:
            dfs(n)
    return cycles


class CircularImportRule(AnalysisRule):
    rule_id = "ARCH-001"
    title = "Circular Internal Module Dependency Detected"
    description = "Detects cycles in statically resolved internal IMPORTS edges from the extracted architecture graph."
    category = "architecture"
    pillar = "architecture"
    default_severity = Severity.HIGH
    default_confidence = Confidence.HIGH

    def supports(self, context: RuleContext) -> bool:
        return bool(context.architecture_graph and context.architecture_graph.get("edges"))

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        graph = context.architecture_graph or {}
        adj: Dict[str, Set[str]] = defaultdict(set)
        for edge in graph.get("edges", []):
            if edge.get("type") == "IMPORTS" and edge.get("source", "").startswith("file:") and edge.get("target", "").startswith("file:"):
                src = edge["source"].replace("file:", "", 1)
                tgt = edge["target"].replace("file:", "", 1)
                if src != tgt:
                    adj[src].add(tgt)

        cycles = _find_cycles(adj)
        findings: List[FindingCandidate] = []
        for cycle in cycles:
            display = " -> ".join(cycle)
            findings.append(FindingCandidate(
                rule_id=self.rule_id,
                title="Circular Static Import Cycle",
                description=f"Internal modules form an import cycle: {display}. Circular dependencies impede refactoring and can trigger initialization errors.",
                category=self.category,
                pillar=self.pillar,
                severity=Severity.HIGH,
                confidence=Confidence.HIGH,
                file_path=cycle[0],
                symbol_name="import_cycle",
                signature=f"cycle:{'|'.join(sorted(set(cycle)))}",
                evidence_summary=f"Graph cycle detection identified {len(cycle) - 1} mutually importing module(s): {display}.",
                recommendation="Break the cycle by extracting shared interfaces/types into a lower-level module.",
                remediation_guidance="Move shared DTOs, enums, or contracts into a dedicated shared module or invert dependencies via abstractions.",
                metadata={"cycle": cycle},
            ))
        return findings


class ExcessiveCouplingRule(AnalysisRule):
    rule_id = "ARCH-002"
    title = "High Internal Module Coupling (Fan-Out)"
    description = "Flags modules that directly import 8 or more distinct internal repository files."
    category = "architecture"
    pillar = "architecture"
    default_severity = Severity.MEDIUM
    default_confidence = Confidence.MEDIUM

    def supports(self, context: RuleContext) -> bool:
        return bool(context.architecture_graph and context.architecture_graph.get("edges"))

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        graph = context.architecture_graph or {}
        fan_out: Dict[str, Set[str]] = defaultdict(set)
        for edge in graph.get("edges", []):
            if edge.get("type") == "IMPORTS" and edge.get("source", "").startswith("file:") and edge.get("target", "").startswith("file:"):
                fan_out[edge["source"].replace("file:", "", 1)].add(edge["target"].replace("file:", "", 1))

        findings: List[FindingCandidate] = []
        for src, targets in sorted(fan_out.items()):
            if len(targets) >= 8:
                findings.append(FindingCandidate(
                    rule_id=self.rule_id,
                    title=f"High Module Fan-Out ({len(targets)} internal imports)",
                    description=f"'{src}' directly depends on {len(targets)} internal modules, increasing blast radius during changes.",
                    category=self.category,
                    pillar=self.pillar,
                    severity=Severity.MEDIUM,
                    confidence=Confidence.MEDIUM,
                    file_path=src,
                    symbol_name=src.split("/")[-1],
                    signature="high_fan_out",
                    evidence_summary=f"Static import graph recorded {len(targets)} internal dependencies originating from '{src}'.",
                    recommendation="Introduce a facade/service coordinator or split responsibilities cleanly.",
                    remediation_guidance="Note: composition roots (e.g., main.py/router.py) naturally aggregate imports; review domain modules first for excessive coupling.",
                    metadata={"fan_out": len(targets), "targets": sorted(list(targets))[:12]},
                ))
        return findings


class FlatProjectStructureRule(AnalysisRule):
    rule_id = "ARCH-003"
    title = "Flat Source Layout With Limited Separation of Concerns"
    description = "Flags repositories placing many source files in a single flat directory without modular sub-packages."
    category = "architecture"
    pillar = "architecture"
    default_severity = Severity.LOW
    default_confidence = Confidence.MEDIUM

    def supports(self, context: RuleContext) -> bool:
        return len(context.tree_paths) >= 8

    def analyze(self, context: RuleContext) -> List[FindingCandidate]:
        source_exts = (".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".go", ".rs", ".cpp", ".c")
        source_files = [p.replace("\\", "/") for p in context.tree_paths if p.lower().endswith(source_exts)]
        if len(source_files) < 8:
            return []
        root_level = [p for p in source_files if "/" not in p]
        if len(root_level) / len(source_files) >= 0.75:
            return [FindingCandidate(
                rule_id=self.rule_id,
                title=self.title,
                description=f"{len(root_level)} of {len(source_files)} source files reside at the repository root without layered packages.",
                category=self.category,
                pillar=self.pillar,
                severity=Severity.LOW,
                confidence=Confidence.MEDIUM,
                symbol_name="repository_layout",
                signature="flat_layout",
                evidence_summary=f"{int((len(root_level) / len(source_files)) * 100)}% of source files sit in the root directory.",
                recommendation="Organize source modules into clear domain or architectural packages (e.g., api/, services/, models/, utils/).",
                remediation_guidance="Group entrypoints, business logic, data models, and tests into separate folders to clarify ownership and dependencies.",
                metadata={"root_files": len(root_level), "total_source_files": len(source_files)},
            )]
        return []
