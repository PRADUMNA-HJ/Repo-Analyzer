"""Tests for Part 3 Shareable Public Reports."""
import asyncio
import uuid
from sqlalchemy import select

from app.db.session import AsyncSessionLocal
from app.models.part3 import ShareableReport


def _register_faculty(client):
    email = f"sharefac_{uuid.uuid4().hex[:8]}@university.edu"
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongTestPassword123!",
            "full_name": "Share Faculty",
            "department": "CSE",
            "role": "FACULTY",
        },
    )
    assert resp.status_code in (200, 201), resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_shareable_report_token_hashing_filtering_and_revocation(client):
    fac_headers = _register_faculty(client)

    # Generate demo analysis snapshot
    ana = client.post("/api/v1/analysis", json={"github_url": "https://github.com/octocat/Hello-World", "demo_mode": True})
    assert ana.status_code == 200, ana.text
    analysis_id = ana.json()["analysis_id"]

    # Add a confidential faculty review note (must NOT leak in default shared report)
    note_resp = client.post(
        f"/api/v1/evaluations/{analysis_id}/reviews",
        headers=fac_headers,
        json={
            "overall_comment": "CONFIDENTIAL INTERNAL FACULTY NOTE",
            "accreditation_verdict": "APPROVED",
        },
    )
    assert note_resp.status_code in (200, 201), note_resp.text

    # Create shareable report hiding findings & reviewer comments
    create = client.post(
        "/api/v1/reports/share",
        headers=fac_headers,
        json={
            "analysis_id": analysis_id,
            "visible_sections": {
                "overview": True,
                "scores": True,
                "projects": True,
                "tech_stack": True,
                "findings": False,
                "architecture": False,
                "recommendations": True,
                "reviewer_comments": False,
            },
            "include_reviewer_comments": False,
            "expiry_days": 7,
        },
    )
    assert create.status_code == 201, create.text
    data = create.json()
    raw_token = data["share_token"]
    report_id = data["id"]

    # Verify DB stores ONLY hash — never the raw token
    async def _check_db():
        async with AsyncSessionLocal() as db:
            res = await db.execute(select(ShareableReport).where(ShareableReport.id == report_id))
            row = res.scalar_one()
            assert row.token_hash != raw_token
            assert len(row.token_hash) == 64

    asyncio.run(_check_db())

    # Public read-only access succeeds WITHOUT authentication
    pub = client.get(f"/api/v1/shared/{raw_token}")
    assert pub.status_code == 200, pub.text
    pub_json = pub.json()
    assert "overview" in pub_json
    assert "findings" not in pub_json
    assert "reviewer_comments" not in pub_json
    assert "CONFIDENTIAL INTERNAL FACULTY NOTE" not in pub.text

    # Invalid token rejected with 404
    bad = client.get("/api/v1/shared/does_not_exist_token")
    assert bad.status_code == 404

    # Regenerating token rotates access and invalidates previous token
    regen = client.post(f"/api/v1/reports/{report_id}/regenerate", headers=fac_headers)
    assert regen.status_code == 200
    new_token = regen.json()["share_token"]
    assert new_token != raw_token
    assert client.get(f"/api/v1/shared/{raw_token}").status_code == 404
    assert client.get(f"/api/v1/shared/{new_token}").status_code == 200

    # Revoking blocks access with 410 Gone
    rev = client.post(f"/api/v1/reports/{report_id}/revoke", headers=fac_headers)
    assert rev.status_code == 200
    assert rev.json()["status"] == "REVOKED"
    assert client.get(f"/api/v1/shared/{new_token}").status_code == 410
