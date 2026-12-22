"""Transparent, deterministic prioritization algorithm for improvement tasks.

Formula (documented in docs/IMPROVEMENT_PLANNER.md):
    raw_score = (severity_base * confidence_weight)
                + domain_impact_bonus
                + file_spread_bonus
                + critical_module_bonus
                + actionability_bonus
Clamped to [0.0, 100.0]:
  - >= 75.0 -> CRITICAL
  - >= 50.0 -> HIGH
  - >= 28.0 -> MEDIUM
  - <  28.0 -> LOW
"""
from typing import List, Tuple
from app.models.intelligence import AnalysisFinding

_SEVERITY_BASE = {
    "CRITICAL": 60.0,
    "HIGH": 45.0,
    "MEDIUM": 26.0,
    "LOW": 12.0,
    "INFO": 5.0,
}

_CONFIDENCE_WEIGHT = {
    "HIGH": 1.0,
    "MEDIUM": 0.85,
    "LOW": 0.55,
}

_CRITICAL_PATH_HINTS = ("auth", "security", "config", "settings", "main", "router", "db", "session", "payment", "middleware")


def calculate_task_priority(
    findings: List[AnalysisFinding],
) -> Tuple[str, float, str]:
    """Compute (priority_label, priority_score, reasoning_explanation) for grouped findings."""
    if not findings:
        return "LOW", 10.0, "Manual/custom task with no linked static finding; default LOW priority."

    # Primary signal: highest weighted severity*confidence finding in group
    best_base = 0.0
    best_sev = "INFO"
    best_conf = "MEDIUM"
    for f in findings:
        sev = (f.severity or "INFO").upper()
        conf = (f.confidence or "MEDIUM").upper()
        w = _SEVERITY_BASE.get(sev, 10.0) * _CONFIDENCE_WEIGHT.get(conf, 0.75)
        if w > best_base:
            best_base = w
            best_sev = sev
            best_conf = conf

    categories = {(f.category or "").lower() for f in findings}
    domain_bonus = 0.0
    domain_notes = []
    if "security" in categories:
        domain_bonus += 14.0 if best_conf != "LOW" else 5.0
        domain_notes.append("security impact")
    elif "reliability" in categories:
        domain_bonus += 8.0
        domain_notes.append("reliability impact")
    elif "architecture" in categories:
        domain_bonus += 7.0
        domain_notes.append("architectural impact")
    elif "testing" in categories:
        domain_bonus += 6.0
        domain_notes.append("test coverage gap")

    distinct_files = {f.file_path for f in findings if f.file_path}
    spread_bonus = min(12.0, max(0, len(distinct_files) - 1) * 3.0)

    touches_critical = any(
        any(h in (fp or "").lower() for h in _CRITICAL_PATH_HINTS)
        for fp in distinct_files
    )
    critical_bonus = 8.0 if touches_critical else 0.0

    actionability_bonus = 5.0 if any(f.remediation_guidance for f in findings) else 0.0

    total = round(min(100.0, max(0.0, best_base + domain_bonus + spread_bonus + critical_bonus + actionability_bonus)), 1)

    if total >= 75.0:
        priority = "CRITICAL"
    elif total >= 50.0:
        priority = "HIGH"
    elif total >= 28.0:
        priority = "MEDIUM"
    else:
        priority = "LOW"

    reasons = [
        f"Base {best_sev} severity × {best_conf} confidence = {best_base:.1f}",
    ]
    if domain_notes:
        reasons.append(f"+{domain_bonus:.0f} ({', '.join(domain_notes)})")
    if spread_bonus > 0:
        reasons.append(f"+{spread_bonus:.0f} ({len(distinct_files)} affected files)")
    if critical_bonus > 0:
        reasons.append(f"+{critical_bonus:.0f} (critical module path)")
    if actionability_bonus > 0:
        reasons.append(f"+{actionability_bonus:.0f} (actionable remediation)")

    return priority, total, f"Score {total:.1f}/100 → {priority}. Factors: " + "; ".join(reasons) + "."
