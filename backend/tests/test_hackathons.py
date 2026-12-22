"""Tests for Part 3 Hackathon Evaluation Workspace."""
from datetime import datetime, timedelta, timezone
import uuid


def _register_and_login(client, role: str):
    email = f"{role.lower()}_{uuid.uuid4().hex[:8]}@university.edu"
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongTestPassword123!",
            "full_name": f"Test {role}",
            "department": "CSE",
            "role": role,
        },
    )
    assert resp.status_code in (200, 201), resp.text
    token = resp.json()["access_token"]
    user_id = resp.json()["user"]["id"]
    return {"Authorization": f"Bearer {token}"}, user_id


def test_hackathon_lifecycle_rubric_blind_judging_and_pdf(client):
    fac_headers, fac_id = _register_and_login(client, "FACULTY")
    rev_headers, rev_id = _register_and_login(client, "REVIEWER")
    stu_headers, stu_id = _register_and_login(client, "STUDENT")

    now = datetime.now(timezone.utc)
    # Invalid dates (end before start) rejected
    bad_dates = client.post(
        "/api/v1/hackathons",
        headers=fac_headers,
        json={
            "name": "Bad Dates Hack",
            "start_date": now.isoformat(),
            "end_date": (now - timedelta(days=1)).isoformat(),
            "submission_deadline": now.isoformat(),
        },
    )
    assert bad_dates.status_code == 422

    # Invalid rubric weights (!= 100) rejected
    bad_rubric = client.post(
        "/api/v1/hackathons",
        headers=fac_headers,
        json={
            "name": "Bad Rubric Hack",
            "start_date": now.isoformat(),
            "end_date": (now + timedelta(days=10)).isoformat(),
            "submission_deadline": (now + timedelta(days=5)).isoformat(),
            "rubric_json": [{"criterion_id": "x", "name": "X", "max_score": 10, "weight": 60}],
        },
    )
    assert bad_rubric.status_code == 422

    # Create valid blind-judging hackathon
    hk_resp = client.post(
        "/api/v1/hackathons",
        headers=fac_headers,
        json={
            "name": f"Spring Buildathon {uuid.uuid4().hex[:5]}",
            "theme": "Developer Intelligence",
            "start_date": (now - timedelta(days=1)).isoformat(),
            "end_date": (now + timedelta(days=14)).isoformat(),
            "submission_deadline": (now + timedelta(days=7)).isoformat(),
            "blind_judging": True,
            "max_team_size": 2,
            "status": "SUBMISSION_OPEN",
        },
    )
    assert hk_resp.status_code == 201, hk_resp.text
    hk_id = hk_resp.json()["id"]

    # Student cannot create hackathons
    forb = client.post(
        "/api/v1/hackathons",
        headers=stu_headers,
        json={
            "name": "Unauthorized Hack",
            "start_date": now.isoformat(),
            "end_date": (now + timedelta(days=5)).isoformat(),
            "submission_deadline": (now + timedelta(days=2)).isoformat(),
        },
    )
    assert forb.status_code == 403

    # Create team as student
    team_resp = client.post(
        f"/api/v1/hackathons/{hk_id}/teams",
        headers=stu_headers,
        json={"name": "Quantum Coders", "description": "Our team"},
    )
    assert team_resp.status_code == 201, team_resp.text
    team_id = team_resp.json()["id"]

    # Duplicate team membership prevented when allow_multi_team=False
    dup_team = client.post(
        f"/api/v1/hackathons/{hk_id}/teams",
        headers=stu_headers,
        json={"name": "Second Team"},
    )
    assert dup_team.status_code == 409

    # Create analysis snapshot in demo mode to link technical score
    ana = client.post("/api/v1/analysis", json={"github_url": "https://github.com/octocat/Hello-World", "demo_mode": True})
    assert ana.status_code == 200, ana.text
    analysis_id = ana.json().get("analysis_id")

    # Submit project v1
    sub_resp = client.post(
        f"/api/v1/hackathons/{hk_id}/submissions",
        headers=stu_headers,
        json={
            "team_id": team_id,
            "project_name": "ScopeBot",
            "short_description": "Automated code insights",
            "github_url": "https://github.com/octocat/Hello-World",
            "analysis_id": analysis_id,
            "commit_sha": "abc1234567890",
        },
    )
    assert sub_resp.status_code == 201, sub_resp.text
    sub_id = sub_resp.json()["id"]
    assert sub_resp.json()["current_version"] == 1

    # Update submission -> creates version 2
    upd = client.put(
        f"/api/v1/hackathons/{hk_id}/submissions/{sub_id}",
        headers=stu_headers,
        json={"short_description": "Updated v2 description", "commit_sha": "def9876543210"},
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["current_version"] == 2
    assert len(upd.json()["versions"]) == 2

    # Blind judging masks team name for reviewer
    rev_list = client.get(f"/api/v1/hackathons/{hk_id}/submissions", headers=rev_headers)
    assert rev_list.status_code == 200
    assert rev_list.json()["blind_judging"] is True
    assert rev_list.json()["submissions"][0]["blind_masked"] is True
    assert rev_list.json()["submissions"][0]["team_id"] is None
    assert "Quantum Coders" not in rev_list.json()["submissions"][0]["team_name"]

    # Assign reviewer and submit draft -> finalize evaluation
    asn = client.post(
        f"/api/v1/hackathons/{hk_id}/assignments",
        headers=fac_headers,
        json={"submission_id": sub_id, "reviewer_user_id": rev_id},
    )
    assert asn.status_code == 201, asn.text

    # Self-review prevention (student cannot be assigned to own team's submission)
    self_asn = client.post(
        f"/api/v1/hackathons/{hk_id}/assignments",
        headers=fac_headers,
        json={"submission_id": sub_id, "reviewer_user_id": stu_id},
    )
    assert self_asn.status_code == 409

    rubric_scores = {
        "innovation": 9,
        "problem_relevance": 8,
        "technical_implementation": 9,
        "real_world_impact": 8,
        "user_experience": 7,
        "scalability_feasibility": 8,
        "presentation_quality": 9,
    }
    draft = client.post(
        f"/api/v1/hackathons/{hk_id}/submissions/{sub_id}/evaluations",
        headers=rev_headers,
        json={"criterion_scores": rubric_scores, "comments": "Great work", "finalize": False},
    )
    assert draft.status_code == 200
    assert draft.json()["status"] == "DRAFT"

    final_ev = client.post(
        f"/api/v1/hackathons/{hk_id}/submissions/{sub_id}/evaluations",
        headers=rev_headers,
        json={"criterion_scores": rubric_scores, "comments": "Finalized review", "finalize": True},
    )
    assert final_ev.status_code == 200
    assert final_ev.json()["status"] == "FINALIZED"

    # Re-modifying finalized review is blocked
    re_edit = client.post(
        f"/api/v1/hackathons/{hk_id}/submissions/{sub_id}/evaluations",
        headers=rev_headers,
        json={"criterion_scores": rubric_scores, "finalize": True},
    )
    assert re_edit.status_code == 409

    # Publish results -> leaderboard unmasked & accessible publicly
    pub = client.post(f"/api/v1/hackathons/{hk_id}/publish-results", headers=fac_headers, json={"aggregation_method": "average"})
    assert pub.status_code == 200, pub.text
    lb = client.get(f"/api/v1/hackathons/{hk_id}/leaderboard")
    assert lb.status_code == 200
    assert lb.json()["published"] is True
    assert lb.json()["rankings"][0]["team_name"] == "Quantum Coders"
    assert lb.json()["rankings"][0]["human_score"] is not None
    assert lb.json()["rankings"][0]["technical_score"] is not None

    # Audit logs recorded
    audit = client.get(f"/api/v1/hackathons/{hk_id}/audit", headers=fac_headers)
    assert audit.status_code == 200
    actions = {a["action"] for a in audit.json()["audit_logs"]}
    assert "CREATED" in actions
    assert "SUBMISSION_CREATED" in actions
    assert "EVALUATION_FINALIZED" in actions
    assert "RESULTS_PUBLISHED" in actions

    # Hackathon PDF export works and starts with %PDF
    pdf = client.get(f"/api/v1/hackathons/{hk_id}/submissions/{sub_id}/pdf", headers=fac_headers)
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
