"""Groups related static findings into practical, deduplicated development tasks."""
from collections import defaultdict
from typing import Any, Dict, List, Tuple
from app.improvement_planner.prioritization import calculate_task_priority
from app.models.intelligence import AnalysisFinding

# Logical grouping definitions so related repetitive findings become one cohesive task
_GROUP_DEFINITIONS: Dict[str, Dict[str, Any]] = {
    "SEC-001": {
        "group_key": "secrets_management",
        "title": "Centralize application secrets and configuration management",
        "category": "security",
        "complexity": "MEDIUM",
        "prerequisites": ["Audit environment variable conventions", "Ensure .env is listed in .gitignore"],
    },
    "SEC-002": {
        "group_key": "dynamic_execution",
        "title": "Eliminate dangerous dynamic code execution patterns",
        "category": "security",
        "complexity": "MEDIUM",
        "prerequisites": ["Review all call sites receiving external or dynamic input"],
    },
    "SEC-003": {
        "group_key": "subprocess_safety",
        "title": "Harden subprocess invocations against command injection",
        "category": "security",
        "complexity": "SMALL",
        "prerequisites": ["Identify command arguments passed to subprocess calls"],
    },
    "SEC-004": {
        "group_key": "tls_endpoints",
        "title": "Enforce HTTPS/TLS for external service endpoints",
        "category": "security",
        "complexity": "SMALL",
        "prerequisites": ["Confirm external endpoint supports HTTPS"],
    },
    "SEC-005": {
        "group_key": "xss_sanitization",
        "title": "Sanitize raw HTML rendering to reduce XSS risk",
        "category": "security",
        "complexity": "SMALL",
        "prerequisites": ["Audit whether rendered HTML originates from untrusted input"],
    },
    "SEC-006": {
        "group_key": "config_hardening",
        "title": "Harden insecure debug and CORS configuration defaults",
        "category": "security",
        "complexity": "SMALL",
        "prerequisites": ["List explicit allowed production origins"],
    },
    "TEST-001": {
        "group_key": "test_foundation",
        "title": "Establish automated unit and integration test suite",
        "category": "testing",
        "complexity": "LARGE",
        "prerequisites": ["Choose test runner matching primary language (e.g., pytest, vitest, go test)"],
    },
    "TEST-002": {
        "group_key": "test_assertions",
        "title": "Add meaningful assertions to empty test files",
        "category": "testing",
        "complexity": "SMALL",
        "prerequisites": [],
    },
    "TEST-003": {
        "group_key": "module_test_coverage",
        "title": "Add targeted unit tests for core service and utility modules",
        "category": "testing",
        "complexity": "MEDIUM",
        "prerequisites": ["Identify key happy paths and error edge cases"],
    },
    "TEST-004": {
        "group_key": "ci_pipeline",
        "title": "Configure automated CI workflow for tests and builds",
        "category": "testing",
        "complexity": "SMALL",
        "prerequisites": ["Verify local build and test commands pass cleanly"],
    },
    "DOC-001": {
        "group_key": "readme_creation",
        "title": "Create comprehensive project README documentation",
        "category": "documentation",
        "complexity": "SMALL",
        "prerequisites": [],
    },
    "DOC-002": {
        "group_key": "readme_setup",
        "title": "Add local installation and setup guide to README",
        "category": "documentation",
        "complexity": "SMALL",
        "prerequisites": [],
    },
    "DOC-003": {
        "group_key": "env_template",
        "title": "Document required environment variables with .env.example",
        "category": "documentation",
        "complexity": "SMALL",
        "prerequisites": [],
    },
    "DOC-004": {
        "group_key": "public_docstrings",
        "title": "Document public Python modules and functions",
        "category": "documentation",
        "complexity": "MEDIUM",
        "prerequisites": [],
    },
    "ARCH-001": {
        "group_key": "circular_imports",
        "title": "Break circular static module import cycles",
        "category": "architecture",
        "complexity": "MEDIUM",
        "prerequisites": ["Map shared types/interfaces involved in the import cycle"],
    },
    "ARCH-002": {
        "group_key": "module_coupling",
        "title": "Reduce excessive module coupling (high fan-out)",
        "category": "architecture",
        "complexity": "LARGE",
        "prerequisites": ["Confirm whether module is a composition root before refactoring"],
    },
    "ARCH-003": {
        "group_key": "project_structure",
        "title": "Organize flat source files into modular packages",
        "category": "architecture",
        "complexity": "MEDIUM",
        "prerequisites": [],
    },
    "REL-001": {
        "group_key": "exception_handling",
        "title": "Replace bare or silent exception handlers with explicit error handling",
        "category": "reliability",
        "complexity": "SMALL",
        "prerequisites": [],
    },
    "REL-002": {
        "group_key": "io_resilience",
        "title": "Add targeted error handling and timeouts around I/O operations",
        "category": "reliability",
        "complexity": "MEDIUM",
        "prerequisites": [],
    },
}

_STRATEGY_CATEGORIES = {
    "FULL": None,
    "TOP_PRIORITY": None,
    "SECURITY_FIRST": {"security", "reliability"},
    "MAINTAINABILITY": {"maintainability", "architecture", "code_structure", "performance"},
    "DOCUMENTATION": {"documentation"},
    "TESTING": {"testing"},
}


def generate_task_specs(
    findings: List[AnalysisFinding],
    strategy: str = "FULL",
    selected_finding_ids: List[str] | None = None,
) -> List[Dict[str, Any]]:
    """Convert persisted findings into prioritized, grouped, actionable task specs."""
    strat = (strategy or "FULL").upper()
    eligible = [f for f in findings if f.status not in ("RESOLVED", "ACCEPTED_RISK")]

    if strat == "CUSTOM" and selected_finding_ids:
        sel = set(selected_finding_ids)
        eligible = [f for f in eligible if f.id in sel]
    elif strat in _STRATEGY_CATEGORIES and _STRATEGY_CATEGORIES[strat]:
        allowed_cats = _STRATEGY_CATEGORIES[strat]
        eligible = [f for f in eligible if (f.category or "").lower() in allowed_cats]

    grouped: Dict[str, Tuple[str, str, str, List[str], List[AnalysisFinding]]] = {}
    for f in eligible:
        cfg = _GROUP_DEFINITIONS.get(f.rule_id)
        if cfg:
            gkey = cfg["group_key"]
            title = cfg["title"]
            category = cfg["category"]
            complexity = cfg["complexity"]
            prereqs = list(cfg["prerequisites"])
        else:
            gkey = f"rule:{f.rule_id}"
            title = f.title
            category = f.category or "maintainability"
            complexity = "MEDIUM" if f.severity in ("HIGH", "CRITICAL") else "SMALL"
            prereqs = []

        if gkey not in grouped:
            grouped[gkey] = (title, category, complexity, prereqs, [])
        grouped[gkey][4].append(f)

    specs: List[Dict[str, Any]] = []
    for gkey, (title, category, complexity, prereqs, group_findings) in grouped.items():
        priority, score, reasoning = calculate_task_priority(group_findings)
        affected_files = sorted({f.file_path for f in group_findings if f.file_path})
        source_refs = [
            {
                "finding_id": f.id,
                "rule_id": f.rule_id,
                "file_path": f.file_path,
                "start_line": f.start_line,
                "end_line": f.end_line,
                "severity": f.severity,
                "fingerprint": f.fingerprint,
            }
            for f in group_findings
        ]

        # Build concrete file-grounded steps
        steps: List[str] = []
        if affected_files:
            listed = ", ".join(affected_files[:4]) + (" (and related files)" if len(affected_files) > 4 else "")
            steps.append(f"Inspect affected repository file(s): {listed}.")
        else:
            steps.append("Inspect repository structure and relevant configuration files.")
        primary = group_findings[0]
        steps.append(primary.remediation_guidance or primary.recommendation)
        steps.append("Add or update targeted automated tests covering the modified behavior.")
        steps.append("Run the local test suite and verify all checks pass.")
        steps.append("Re-run RepoScope analysis on the updated commit and verify linked findings disappear.")

        acceptance_criteria = [
            f"All {len(group_findings)} linked finding(s) ({', '.join(sorted({f.rule_id for f in group_findings}))}) are addressed or explicitly documented as accepted risk.",
            "No existing tests regress after the change.",
            "Subsequent RepoScope snapshot confirms linked finding fingerprints are absent (verified status).",
        ]

        specs.append({
            "group_key": gkey,
            "title": title,
            "description": f"Addresses {len(group_findings)} finding(s) across {len(affected_files) or 1} location(s) in category '{category}'.",
            "problem_explanation": primary.description,
            "proposed_solution": primary.recommendation,
            "affected_files": affected_files,
            "source_references": source_refs,
            "priority": priority,
            "priority_score": score,
            "priority_reasoning": reasoning,
            "complexity": complexity,
            "category": category,
            "prerequisites": prereqs,
            "steps": steps,
            "acceptance_criteria": acceptance_criteria,
            "verification_instructions": "Commit your changes, run a new RepoScope analysis on the latest revision, then click 'Verify Against Latest Scan' to check the linked finding fingerprints.",
            "findings": group_findings,
        })

    # Sort descending by deterministic priority score
    specs.sort(key=lambda s: (-s["priority_score"], s["title"]))
    if strat == "TOP_PRIORITY":
        specs = specs[:5]
    return specs
