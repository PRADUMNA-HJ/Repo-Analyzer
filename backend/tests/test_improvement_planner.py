import asyncio
from datetime import datetime, timezone
import uuid
from fastapi.testclient import TestClient

from app.db.session import AsyncSessionLocal
from app.improvement_planner.prioritization import calculate_task_priority
from app.models.evaluation import Evaluation
from app.models.intelligence import AnalysisFinding, ArchitectureSnapshot


async def _seed_analysis_pair():
    a1 = str(uuid.uuid4())
    a2 = str(uuid.uuid4())
    a3 = str(uuid.uuid4())
    now = datetime.now(timezone.utc)

    async with AsyncSessionLocal() as db:
        for aid, sha in ((a1, "aaa1111"), (a2, "bbb2222"), (a3, "ccc3333")):
            db.add(Evaluation(
                id=aid, target_type="repository", target_identifier="org/planner-demo",
                is_demo=False, overall_score=7.5, branch="main", commit_sha=sha, evaluation_date=now,
            ))
        await db.flush()

        # Two related SEC-001 findings in a1 (should group into ONE secrets management task!)
        common = dict(repository_name="planner-demo", recommendation="Use env vars", remediation_guidance="Migrate to env vars", status="OPEN", created_at=now)
        db.add_all([
            AnalysisFinding(
                id=str(uuid.uuid4()), analysis_id=a1, rule_id="SEC-001", title="Hardcoded API key",
                description="Literal key", category="security", pillar="security",
                severity="CRITICAL", confidence="HIGH", file_path="app/config.py", start_line=10,
                evidence_summary="Redacted", fingerprint="fp-sec-1", **common,
            ),
            AnalysisFinding(
                id=str(uuid.uuid4()), analysis_id=a1, rule_id="SEC-001", title="Hardcoded DB password",
                description="Literal password", category="security", pillar="security",
                severity="HIGH", confidence="MEDIUM", file_path="app/settings.py", start_line=22,
                evidence_summary="Redacted", fingerprint="fp-sec-2", **common,
            ),
            AnalysisFinding(
                id=str(uuid.uuid4()), analysis_id=a1, rule_id="DOC-002", title="Missing setup docs",
                description="No install guide", category="documentation", pillar="documentation",
                severity="LOW", confidence="MEDIUM", file_path="README.md", start_line=1,
                evidence_summary="No setup section", fingerprint="fp-doc-1", **common,
            ),
            # In a2, SEC findings remain open, DOC finding is gone
            AnalysisFinding(
                id=str(uuid.uuid4()), analysis_id=a2, rule_id="SEC-001", title="Hardcoded API key",
                description="Literal key", category="security", pillar="security",
                severity="CRITICAL", confidence="HIGH", file_path="app/config.py", start_line=10,
                evidence_summary="Redacted", fingerprint="fp-sec-1", **common,
            ),
        ])
        # In a3, DOC finding is absent AND app/config.py had a parse error (must NOT verify!)
        db.add(ArchitectureSnapshot(
            id=str(uuid.uuid4()), analysis_id=a3, repository_name="planner-demo",
            nodes_json=[{"id": "file:app/config.py", "type": "FILE", "label": "config.py", "file_path": "app/config.py", "metadata": {"parse_error": "SyntaxError"}}],
            edges_json=[], stats_json={},
        ))
        await db.commit()
    return a1, a2, a3


def test_prioritization_security_ranks_above_docs() -> None:
    sec = AnalysisFinding(
        id="1", analysis_id="a", rule_id="SEC-001", title="Key", description="d",
        category="security", pillar="security", severity="CRITICAL", confidence="HIGH",
        file_path="app/auth/config.py", evidence_summary="e", recommendation="r",
        remediation_guidance="g", status="OPEN", fingerprint="f1",
    )
    doc = AnalysisFinding(
        id="2", analysis_id="a", rule_id="DOC-002", title="Doc", description="d",
        category="documentation", pillar="documentation", severity="LOW", confidence="LOW",
        file_path="README.md", evidence_summary="e", recommendation="r",
        remediation_guidance="", status="OPEN", fingerprint="f2",
    )
    p_sec, s_sec, r_sec = calculate_task_priority([sec])
    p_doc, s_doc, _ = calculate_task_priority([doc])
    assert p_sec == "CRITICAL"
    assert s_sec > s_doc
    assert "CRITICAL" in r_sec
    assert p_doc == "LOW"


def test_planner_grouping_workflow_and_verification(client: TestClient) -> None:
    a1, a2, a3 = asyncio.run(_seed_analysis_pair())

    # 1. Create FULL plan — 2 SEC-001 findings must group into 1 task
    create_res = client.post("/api/v1/improvement-plans", json={"analysis_id": a1, "strategy": "FULL"})
    assert create_res.status_code == 201
    plan = create_res.json()
    assert len(plan["tasks"]) == 2
    sec_task = next(t for t in plan["tasks"] if t["category"] == "security")
    doc_task = next(t for t in plan["tasks"] if t["category"] == "documentation")
    assert sec_task["linked_finding_count"] == 2
    assert sec_task["priority_score"] > doc_task["priority_score"]

    # 2. Update status to COMPLETED + personal notes
    upd = client.patch(f"/api/v1/improvement-tasks/{sec_task['id']}", json={"status": "COMPLETED", "user_notes": "Moved to .env"})
    assert upd.status_code == 200
    assert upd.json()["status"] == "COMPLETED"
    assert upd.json()["user_edited"] is True

    # 3. Verify against a2 where fp-sec-1 STILL EXISTS -> outcome STILL_OPEN & reopened
    v_open = client.post(f"/api/v1/improvement-tasks/{sec_task['id']}/verify", json={"target_analysis_id": a2})
    assert v_open.status_code == 200
    assert v_open.json()["outcome"] == "STILL_OPEN"

    # 4. Verify doc_task against a2 where fp-doc-1 is cleanly absent -> VERIFIED
    v_ok = client.post(f"/api/v1/improvement-tasks/{doc_task['id']}/verify", json={"target_analysis_id": a2})
    assert v_ok.status_code == 200
    assert v_ok.json()["outcome"] == "VERIFIED"

    # 5. Verify sec_task against a3 where app/config.py had a parse error -> MANUAL_REVIEW_REQUIRED (never falsely verified!)
    v_unv = client.post(f"/api/v1/improvement-tasks/{sec_task['id']}/verify", json={"target_analysis_id": a3})
    assert v_unv.status_code == 200
    assert v_unv.json()["outcome"] == "MANUAL_REVIEW_REQUIRED"

    # 6. Add custom task and check progress endpoint
    cust = client.post(f"/api/v1/improvement-plans/{plan['id']}/tasks", json={"title": "Add rate limiting", "description": "Limit auth", "priority": "HIGH", "complexity": "SMALL", "category": "security"})
    assert cust.status_code == 201
    prog = client.get(f"/api/v1/improvement-plans/{plan['id']}/progress")
    assert prog.status_code == 200
    assert prog.json()["total_tasks"] == 3
