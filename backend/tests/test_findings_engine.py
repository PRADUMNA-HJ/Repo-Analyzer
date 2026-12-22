import pytest
from fastapi.testclient import TestClient

from app.analysis.findings import (
    Confidence,
    RuleContext,
    Severity,
    compute_finding_fingerprint,
    compute_pillar_deductions,
    default_registry,
    redact_secrets,
)
from app.analysis.scoring.scoring_engine import ScoringEngine


def test_rule_registry_unique_ids_and_metadata() -> None:
    rules = default_registry.rules
    assert len(rules) >= 20
    ids = [r.rule_id for r in rules]
    assert len(ids) == len(set(ids))
    meta = default_registry.export_metadata("1.0.0")
    assert all("rule_id" in m and "pillar" in m and "default_severity" in m for m in meta)


def test_secret_redaction_and_hardcoded_credential_rule() -> None:
    fake_secret = "SuperRealSecretValue_99887766"
    fake_token = "ghp_1234567890abcdefghijklmnop"
    ctx = RuleContext(
        repository_name="demo-sec-repo",
        tree_paths=["app/settings.py"],
        file_contents={
            "app/settings.py": (
                f'api_key = "{fake_secret}"\n'
                f'GITHUB = "{fake_token}"\n'
                "def run(cmd):\n"
                "    return eval(cmd)\n"
            )
        },
    )
    findings = default_registry.run_all(ctx)
    sec_findings = [f for f in findings if f.rule_id == "SEC-001"]
    assert len(sec_findings) >= 2

    # Ensure zero secret leakage anywhere in finding fields
    for f in findings:
        blob = " ".join([
            f.title,
            f.description,
            f.evidence_summary,
            f.redacted_excerpt or "",
            f.recommendation,
            f.remediation_guidance,
        ])
        assert fake_secret not in blob
        assert fake_token not in blob

    # Severity and confidence are distinct attributes
    assert any(f.severity == Severity.CRITICAL and f.confidence == Confidence.HIGH for f in sec_findings)
    assert any(f.severity == Severity.HIGH and f.confidence == Confidence.MEDIUM for f in sec_findings)
    assert any(f.rule_id == "SEC-002" for f in findings)
    assert "[REDACTED" in (redact_secrets(f'password = "{fake_secret}"') or "")


def test_fingerprint_stability_ignores_line_shifts() -> None:
    fp1 = compute_finding_fingerprint("SEC-001", "Org/Repo", "backend/config.py", "api_key", "secret_assign:api_key")
    fp2 = compute_finding_fingerprint("SEC-001", "org/repo", "./backend\\config.py", "API_KEY", "secret_assign:api_key")
    fp3 = compute_finding_fingerprint("SEC-002", "org/repo", "backend/config.py", "api_key", "secret_assign:api_key")
    assert fp1 == fp2
    assert fp1 != fp3


def test_scoring_deductions_bounded_and_deduplicated() -> None:
    ctx = RuleContext(
        repository_name="demo-scoring",
        tree_paths=["main.py", "service.py"],
        file_contents={
            "main.py": "def bad(x):\n    try:\n        return eval(x)\n    except:\n        pass\n",
            "service.py": "def ok() -> int:\n    return 1\n",
        },
    )
    findings = default_registry.run_all(ctx)
    # Duplicate the exact same list to verify deduplication prevents double-counting
    ded_single, _ = compute_pillar_deductions(findings)
    ded_double, _ = compute_pillar_deductions(findings + findings)
    assert ded_single == ded_double
    assert all(0.0 <= v <= 5.0 for v in ded_single.values())

    engine = ScoringEngine()
    score, criteria, *_ = engine.calculate_evaluation(
        repo_data={"default_branch": "main"},
        analyzer_results=[],
        tech_categories=[],
        architecture_findings=[],
        doc_data={"has_readme": False},
        doc_findings=[],
        security_findings=[],
        commits_data=[],
        tree_paths=ctx.tree_paths,
        structured_findings=findings,
    )
    assert 0.0 <= score <= 10.0
    assert any(c.deduction_applied > 0 for c in criteria)


def test_findings_api_and_rbac_status_update(client: TestClient) -> None:
    # 1. Rules catalog
    rules_res = client.get("/api/v1/findings/rules")
    assert rules_res.status_code == 200
    assert len(rules_res.json()) >= 20

    # 2. Run demo analysis (persists demo snapshot + structured findings)
    an_res = client.post("/api/v1/analysis", json={"github_url": "https://github.com/octocat", "demo_mode": True})
    assert an_res.status_code == 200
    analysis_id = an_res.json()["analysis_id"]
    assert analysis_id

    # 3. Query findings list with filtering & search
    list_res = client.get(f"/api/v1/analyses/{analysis_id}/findings")
    assert list_res.status_code == 200
    body = list_res.json()
    assert body["summary"]["total"] >= 1
    first_finding = body["items"][0]

    filtered_res = client.get(f"/api/v1/analyses/{analysis_id}/findings?severity={first_finding['severity']}")
    assert filtered_res.status_code == 200
    assert all(it["severity"] == first_finding["severity"] for it in filtered_res.json()["items"])

    # 4. Detail endpoint
    det_res = client.get(f"/api/v1/analyses/{analysis_id}/findings/{first_finding['id']}")
    assert det_res.status_code == 200
    assert det_res.json()["fingerprint"] == first_finding["fingerprint"]

    # 5. Status update requires Faculty/Admin/Reviewer
    unauth = client.patch(
        f"/api/v1/analyses/{analysis_id}/findings/{first_finding['id']}/status",
        json={"status": "ACKNOWLEDGED"},
    )
    assert unauth.status_code == 401

    login = client.post("/api/v1/auth/login", json={"email": "faculty@university.edu", "password": "faculty123"})
    assert login.status_code == 200
    token = login.json()["access_token"]
    upd = client.patch(
        f"/api/v1/analyses/{analysis_id}/findings/{first_finding['id']}/status",
        json={"status": "ACKNOWLEDGED"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "ACKNOWLEDGED"
