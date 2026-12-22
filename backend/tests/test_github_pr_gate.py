"""Tests for Part 3 GitHub PR Quality Gate."""
import hashlib
import hmac
import json
import uuid

from app.core.config import settings
from app.services.github_pr_gate import evaluate_quality_gate, verify_github_webhook_signature


def _sign(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def test_hmac_verification_and_policy_outcomes():
    secret = "test_webhook_secret_123"
    body = b'{"hello":"world"}'
    good_sig = _sign(body, secret)
    assert verify_github_webhook_signature(body, good_sig, secret) is True
    assert verify_github_webhook_signature(body, "sha256=bad", secret) is False
    assert verify_github_webhook_signature(body, None, secret) is False

    # Blocking policy fails on new critical finding
    blocking_policy = {
        "min_score": 6.0,
        "max_new_high_findings": 0,
        "block_new_critical": True,
        "max_security_regression": 0.5,
        "mode": "BLOCKING",
        "require_completed_analysis": True,
    }
    outcome, reasons = evaluate_quality_gate(
        blocking_policy,
        {"head_score": 8.0, "new_critical_findings": 1, "new_high_findings": 0},
    )
    assert outcome == "FAIL"
    assert any("CRITICAL" in r for r in reasons)

    # Analysis error is distinguished from policy failure
    err_outcome, _ = evaluate_quality_gate(blocking_policy, {"analysis_error": "Rate limit exceeded"})
    assert err_outcome == "ERROR"

    # Clean PR passes
    pass_outcome, _ = evaluate_quality_gate(
        blocking_policy,
        {"head_score": 8.2, "new_critical_findings": 0, "new_high_findings": 0, "security_score_delta": 0.1},
    )
    assert pass_outcome == "PASS"

    # Warning mode downgrades violations to WARNING
    warn_policy = {**blocking_policy, "mode": "WARNING"}
    warn_outcome, _ = evaluate_quality_gate(warn_policy, {"head_score": 4.0, "new_critical_findings": 0, "new_high_findings": 0})
    assert warn_outcome == "WARNING"


def test_webhook_signature_dedupe_and_stale_job_protection(client):
    orig_secret = settings.GITHUB_WEBHOOK_SECRET
    orig_token = settings.GITHUB_TOKEN
    settings.GITHUB_WEBHOOK_SECRET = "part3_webhook_test_secret"
    settings.GITHUB_TOKEN = None
    try:
        pr_num = int(uuid.uuid4().int % 90000) + 100
        payload = {
            "action": "opened",
            "repository": {"full_name": "acme/reposcope-demo"},
            "pull_request": {
                "number": pr_num,
                "title": "Add static security check",
                "user": {"login": "dev-author"},
                "base": {"ref": "main", "sha": "1111111aaa"},
                "head": {"ref": "feat/sec", "sha": "2222222bbb", "repo": {"fork": False}},
            },
        }
        raw = json.dumps(payload).encode("utf-8")

        # Invalid signature rejected
        bad = client.post(
            "/api/v1/integrations/github/webhooks",
            content=raw,
            headers={
                "Content-Type": "application/json",
                "X-GitHub-Event": "pull_request",
                "X-GitHub-Delivery": f"del-{uuid.uuid4().hex}",
                "X-Hub-Signature-256": "sha256=invalid",
            },
        )
        assert bad.status_code == 401

        # Valid signed webhook processed
        delivery_id = f"del-{uuid.uuid4().hex}"
        ok = client.post(
            "/api/v1/integrations/github/webhooks",
            content=raw,
            headers={
                "Content-Type": "application/json",
                "X-GitHub-Event": "pull_request",
                "X-GitHub-Delivery": delivery_id,
                "X-Hub-Signature-256": _sign(raw, settings.GITHUB_WEBHOOK_SECRET),
            },
        )
        assert ok.status_code == 200, ok.text
        assert ok.json()["status"] == "ok"
        pr_id = ok.json()["result"]["pull_request_id"]

        # Duplicate delivery is deduplicated
        dup = client.post(
            "/api/v1/integrations/github/webhooks",
            content=raw,
            headers={
                "Content-Type": "application/json",
                "X-GitHub-Event": "pull_request",
                "X-GitHub-Delivery": delivery_id,
                "X-Hub-Signature-256": _sign(raw, settings.GITHUB_WEBHOOK_SECRET),
            },
        )
        assert dup.status_code == 200
        assert dup.json()["status"] == "duplicate"

        # Synchronize with newer head_sha marks previous run stale
        payload["action"] = "synchronize"
        payload["pull_request"]["head"]["sha"] = "3333333ccc"
        raw2 = json.dumps(payload).encode("utf-8")
        ok2 = client.post(
            "/api/v1/integrations/github/webhooks",
            content=raw2,
            headers={
                "Content-Type": "application/json",
                "X-GitHub-Event": "pull_request",
                "X-GitHub-Delivery": f"del-{uuid.uuid4().hex}",
                "X-Hub-Signature-256": _sign(raw2, settings.GITHUB_WEBHOOK_SECRET),
            },
        )
        assert ok2.status_code == 200

        detail = client.get(f"/api/v1/pull-requests/{pr_id}")
        assert detail.status_code == 200
        analyses = detail.json()["analyses"]
        assert len(analyses) == 2
        stale_flags = {a["head_sha"]: a["is_stale"] for a in analyses}
        assert stale_flags["2222222bbb"] is True
        assert stale_flags["3333333ccc"] is False
    finally:
        settings.GITHUB_WEBHOOK_SECRET = orig_secret
        settings.GITHUB_TOKEN = orig_token
