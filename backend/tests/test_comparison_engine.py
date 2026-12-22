import asyncio
from datetime import datetime, timezone
import uuid
from fastapi.testclient import TestClient

from app.db.session import AsyncSessionLocal
from app.models.evaluation import Evaluation
from app.models.intelligence import AnalysisFinding, ArchitectureSnapshot
from app.models.project import EvaluatedProject


async def _seed_two_snapshots(rubric_to: str = "2.1.0", parse_error_in_to: bool = False):
    from_id = str(uuid.uuid4())
    to_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)

    async with AsyncSessionLocal() as db:
        ev1 = Evaluation(
            id=from_id,
            target_type="repository",
            target_identifier="org/alpha",
            is_demo=False,
            methodology_version="2.1.0",
            rubric_version="2.1.0",
            analyzer_version="3.1.0",
            ruleset_version="1.0.0",
            branch="main",
            commit_sha="1111111abcdef",
            overall_score=7.0,
            total_repositories_found=1,
            evaluation_date=now,
        )
        ev2 = Evaluation(
            id=to_id,
            target_type="repository",
            target_identifier="org/alpha",
            is_demo=False,
            methodology_version=rubric_to,
            rubric_version=rubric_to,
            analyzer_version="3.1.0",
            ruleset_version="1.0.0",
            branch="main",
            commit_sha="2222222abcdef",
            overall_score=8.2,
            total_repositories_found=1,
            evaluation_date=now,
        )
        db.add_all([ev1, ev2])
        await db.flush()

        db.add(EvaluatedProject(
            id=f"{from_id}_alpha", evaluation_id=from_id, name="alpha", display_name="Alpha",
            repo_url="https://github.com/org/alpha", overall_score=7.0, rank=1,
            criteria_breakdown=[{"id": "code-quality", "name": "Code Quality", "weight": 20, "score": 6.5}],
        ))
        db.add(EvaluatedProject(
            id=f"{to_id}_alpha", evaluation_id=to_id, name="alpha", display_name="Alpha",
            repo_url="https://github.com/org/alpha", overall_score=8.2, rank=1,
            criteria_breakdown=[{"id": "code-quality", "name": "Code Quality", "weight": 20, "score": 8.4}],
        ))

        # Persistent finding, Resolved (or Unverifiable if parse error), Severity-changed, and New finding
        common = dict(
            repository_name="alpha", category="security", pillar="security",
            confidence="HIGH", recommendation="Fix", remediation_guidance="Fix it",
            status="OPEN", created_at=now,
        )
        db.add_all([
            AnalysisFinding(
                id=str(uuid.uuid4()), analysis_id=from_id, rule_id="MAINT-001", title="Persist",
                description="p", file_path="a.py", evidence_summary="e", fingerprint="fp-persist", severity="LOW", **common
            ),
            AnalysisFinding(
                id=str(uuid.uuid4()), analysis_id=to_id, rule_id="MAINT-001", title="Persist",
                description="p", file_path="a.py", evidence_summary="e", fingerprint="fp-persist", severity="LOW", **common
            ),
            AnalysisFinding(
                id=str(uuid.uuid4()), analysis_id=from_id, rule_id="SEC-002", title="Old issue",
                description="old", file_path="b.py", evidence_summary="e", fingerprint="fp-old", severity="HIGH", **common
            ),
            AnalysisFinding(
                id=str(uuid.uuid4()), analysis_id=from_id, rule_id="REL-001", title="Escalated",
                description="esc", file_path="c.py", evidence_summary="e", fingerprint="fp-esc", severity="LOW", **common
            ),
            AnalysisFinding(
                id=str(uuid.uuid4()), analysis_id=to_id, rule_id="REL-001", title="Escalated",
                description="esc", file_path="c.py", evidence_summary="e", fingerprint="fp-esc", severity="HIGH", **common
            ),
            AnalysisFinding(
                id=str(uuid.uuid4()), analysis_id=to_id, rule_id="SEC-003", title="New issue",
                description="new", file_path="d.py", evidence_summary="e", fingerprint="fp-new", severity="HIGH", **common
            ),
        ])

        db.add(ArchitectureSnapshot(
            id=str(uuid.uuid4()), analysis_id=from_id, repository_name="alpha", default_branch="main",
            commit_sha="1111111abcdef", analyzer_version="3.1.0",
            nodes_json=[
                {"id": "file:a.py", "type": "FILE", "label": "a.py", "file_path": "a.py", "metadata": {}},
                {"id": "file:b.py", "type": "FILE", "label": "b.py", "file_path": "b.py", "metadata": {}},
            ],
            edges_json=[], stats_json={},
        ))
        db.add(ArchitectureSnapshot(
            id=str(uuid.uuid4()), analysis_id=to_id, repository_name="alpha", default_branch="main",
            commit_sha="2222222abcdef", analyzer_version="3.1.0",
            nodes_json=[
                {"id": "file:a.py", "type": "FILE", "label": "a.py", "file_path": "a.py", "metadata": {}},
                {"id": "file:b.py", "type": "FILE", "label": "b.py", "file_path": "b.py", "metadata": {"parse_error": "SyntaxError"} if parse_error_in_to else {}},
                {"id": "file:d.py", "type": "FILE", "label": "d.py", "file_path": "d.py", "metadata": {}},
            ],
            edges_json=[{"source": "file:a.py", "type": "IMPORTS", "target": "file:d.py"}],
            stats_json={},
        ))
        await db.commit()
    return from_id, to_id


def test_comparison_diff_and_unverifiable_protection(client: TestClient) -> None:
    from_id, to_id = asyncio.run(_seed_two_snapshots(rubric_to="2.1.0", parse_error_in_to=True))
    res = client.get(f"/api/v1/analyses/compare?from={from_id}&to={to_id}")
    assert res.status_code == 200
    data = res.json()

    assert data["same_repository"] is True
    assert data["score_comparison_compatible"] is True
    assert data["overall_score_delta"] == 1.2
    assert data["overall_trend"] == "IMPROVED"
    assert data["findings_summary"]["new"] == 1
    assert data["findings_summary"]["persistent"] == 1
    assert data["findings_summary"]["severity_changed"] == 1
    # Because b.py had a parse error in snapshot 2, fp-old must be UNVERIFIABLE, not falsely RESOLVED
    assert data["findings_summary"]["unverifiable"] == 1
    assert data["findings_summary"]["resolved"] == 0
    assert "d.py" in data["architecture_diff"]["added_files"]
    assert data["architecture_diff"]["summary"]["added_dependencies"] == 1


def test_comparison_incompatible_rubric_version_warning(client: TestClient) -> None:
    from_id, to_id = asyncio.run(_seed_two_snapshots(rubric_to="3.0.0", parse_error_in_to=False))
    res = client.get(f"/api/v1/analyses/compare?from={from_id}&to={to_id}")
    assert res.status_code == 200
    data = res.json()
    assert data["score_comparison_compatible"] is False
    assert data["overall_score_delta"] is None
    assert data["overall_trend"] == "UNAVAILABLE"
    assert len(data["compatibility_warnings"]) >= 1
    assert data["findings_summary"]["resolved"] == 1


def test_student_cannot_view_other_students_snapshot(client: TestClient) -> None:
    s1_email = f"s1_{uuid.uuid4().hex[:6]}@uni.edu"
    s2_email = f"s2_{uuid.uuid4().hex[:6]}@uni.edu"
    r1 = client.post("/api/v1/auth/register", json={"email": s1_email, "password": "password123", "full_name": "S1", "department": "CSE", "role": "STUDENT"})
    r2 = client.post("/api/v1/auth/register", json={"email": s2_email, "password": "password123", "full_name": "S2", "department": "CSE", "role": "STUDENT"})
    s1_id = r1.json()["user"]["id"]
    s2_token = r2.json()["access_token"]

    ev_id = str(uuid.uuid4())
    async def seed_private():
        async with AsyncSessionLocal() as db:
            db.add(Evaluation(
                id=ev_id, target_type="repository", target_identifier="s1/private-proj",
                is_demo=False, overall_score=8.0, created_by_user_id=s1_id,
                evaluation_date=datetime.now(timezone.utc),
            ))
            await db.commit()
    asyncio.run(seed_private())

    # Student 2 must be denied
    blocked = client.get(f"/api/v1/analyses/{ev_id}/snapshot", headers={"Authorization": f"Bearer {s2_token}"})
    assert blocked.status_code == 403
