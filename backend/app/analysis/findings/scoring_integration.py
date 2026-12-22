"""Deterministic finding-to-pillar scoring deduction calculator.

Formula (documented in docs/FINDINGS_ENGINE.md):
- Each pillar retains the existing 8-pillar rubric baseline (max 10.0) and weight (sum = 100%).
- Deduplicated findings map to a single primary pillar.
- Each finding contributes a severity-weighted, confidence-scaled penalty:
    penalty = base_severity_weight * confidence_multiplier
- To avoid double-counting or letting one noisy rule destroy a score, each (pillar, rule_id)
  pair is capped at `MAX_PER_RULE_DEDUCTION` (2.5 points) and each pillar's total finding
  penalty is capped at `MAX_PER_PILLAR_DEDUCTION` (5.0 points).
- Final pillar score is clamped to [1.0, 10.0], and overall score is:
    sum(pillar_score * (pillar_weight / 100))
"""
from collections import defaultdict
from typing import Dict, List, Tuple
from app.analysis.findings.finding_models import Confidence, FindingCandidate, Severity

SEVERITY_PENALTY: Dict[str, float] = {
    Severity.CRITICAL.value: 2.0,
    Severity.HIGH.value: 1.0,
    Severity.MEDIUM.value: 0.4,
    Severity.LOW.value: 0.15,
    Severity.INFO.value: 0.0,
}

CONFIDENCE_MULTIPLIER: Dict[str, float] = {
    Confidence.HIGH.value: 1.0,
    Confidence.MEDIUM.value: 0.75,
    Confidence.LOW.value: 0.4,
}

MAX_PER_RULE_DEDUCTION = 2.5
MAX_PER_PILLAR_DEDUCTION = 5.0


def compute_pillar_deductions(
    findings: List[FindingCandidate],
) -> Tuple[Dict[str, float], Dict[str, List[Dict[str, object]]]]:
    """Compute bounded, deduplicated finding deductions per scoring pillar.

    Returns:
        - deductions_by_pillar: {pillar_id: total_deduction}
        - explanations_by_pillar: {pillar_id: [{rule_id, count, applied_deduction, severity, title}]}
    """
    seen_fp = set()
    by_pillar_rule: Dict[str, Dict[str, List[FindingCandidate]]] = defaultdict(lambda: defaultdict(list))

    for f in findings:
        fp = f.fingerprint or f"{f.rule_id}:{f.file_path}:{f.symbol_name}"
        if fp in seen_fp:
            continue
        seen_fp.add(fp)
        by_pillar_rule[f.pillar][f.rule_id].append(f)

    deductions_by_pillar: Dict[str, float] = {}
    explanations_by_pillar: Dict[str, List[Dict[str, object]]] = {}

    for pillar_id, rules_map in by_pillar_rule.items():
        pillar_total = 0.0
        pillar_items: List[Dict[str, object]] = []
        for rule_id, rule_findings in sorted(rules_map.items()):
            raw_rule_penalty = 0.0
            for rf in rule_findings:
                sev_val = rf.severity.value if isinstance(rf.severity, Severity) else str(rf.severity).upper()
                conf_val = rf.confidence.value if isinstance(rf.confidence, Confidence) else str(rf.confidence).upper()
                raw_rule_penalty += SEVERITY_PENALTY.get(sev_val, 0.0) * CONFIDENCE_MULTIPLIER.get(conf_val, 0.75)

            capped_rule = round(min(MAX_PER_RULE_DEDUCTION, raw_rule_penalty), 2)
            remaining_budget = max(0.0, MAX_PER_PILLAR_DEDUCTION - pillar_total)
            applied = round(min(capped_rule, remaining_budget), 2)
            pillar_total = round(pillar_total + applied, 2)

            if applied > 0:
                sev_val = rule_findings[0].severity.value if isinstance(rule_findings[0].severity, Severity) else str(rule_findings[0].severity)
                pillar_items.append({
                    "rule_id": rule_id,
                    "title": rule_findings[0].title,
                    "severity": sev_val,
                    "count": len(rule_findings),
                    "applied_deduction": applied,
                })

        deductions_by_pillar[pillar_id] = pillar_total
        explanations_by_pillar[pillar_id] = pillar_items

    return deductions_by_pillar, explanations_by_pillar


def summarize_findings(findings: List[FindingCandidate]) -> Dict[str, object]:
    """Produce severity and pillar rollup counts."""
    by_severity = {s.value: 0 for s in Severity}
    by_pillar: Dict[str, int] = defaultdict(int)
    for f in findings:
        sev = f.severity.value if isinstance(f.severity, Severity) else str(f.severity).upper()
        by_severity[sev] = by_severity.get(sev, 0) + 1
        by_pillar[f.pillar] += 1
    return {
        "total": len(findings),
        "by_severity": by_severity,
        "by_pillar": dict(by_pillar),
    }
