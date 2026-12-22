"""GitHub Pull Request Quality Gate engine (Part 3)."""
import hashlib
import hmac
import logging
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.core.config import settings

logger = logging.getLogger("reposcope.pr_gate")

BOT_COMMENT_MARKER = "<!-- reposcope-pr-summary -->"


def verify_github_webhook_signature(
    raw_body: bytes,
    signature_header: Optional[str],
    secret: Optional[str],
) -> bool:
    """Verify GitHub X-Hub-Signature-256 HMAC-SHA256 over raw unparsed request bytes."""
    if not secret or not signature_header:
        return False
    if not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(
        secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature_header.strip())


def evaluate_quality_gate(
    policy: Dict[str, Any],
    summary: Dict[str, Any],
) -> Tuple[str, List[str]]:
    """Evaluate a PR analysis summary against a quality gate policy.

    Returns (outcome, reasons) where outcome is PASS | WARNING | FAIL | ERROR.
    Distinguishes analysis errors (ERROR) from policy threshold breaches (FAIL).
    """
    reasons: List[str] = []
    mode = str(policy.get("mode", "WARNING")).upper()  # PASS | WARNING | BLOCKING

    if summary.get("analysis_error"):
        msg = f"Analysis incomplete: {summary.get('analysis_error')}"
        reasons.append(msg)
        if policy.get("require_completed_analysis", True):
            return ("ERROR", reasons)
        return ("WARNING", reasons)

    base_rubric = summary.get("base_rubric_version")
    head_rubric = summary.get("head_rubric_version")
    if base_rubric and head_rubric and base_rubric != head_rubric:
        reasons.append(
            f"Incompatible rubric versions detected (base={base_rubric}, head={head_rubric}); score delta may not be directly comparable."
        )

    violations: List[str] = []
    warnings: List[str] = []

    head_score = summary.get("head_score")
    min_score = float(policy.get("min_score", 6.0))
    if head_score is not None and float(head_score) < min_score:
        violations.append(f"Overall engineering score {float(head_score):.2f} is below policy minimum {min_score:.2f}.")

    new_critical = int(summary.get("new_critical_findings", 0))
    if policy.get("block_new_critical", True) and new_critical > 0:
        violations.append(f"Introduced {new_critical} new CRITICAL finding(s).")

    new_high = int(summary.get("new_high_findings", 0))
    max_new_high = int(policy.get("max_new_high_findings", 0))
    if new_high > max_new_high:
        violations.append(f"Introduced {new_high} new HIGH finding(s) (policy limit: {max_new_high}).")

    security_delta = summary.get("security_score_delta")
    max_sec_reg = float(policy.get("max_security_regression", 0.5))
    if security_delta is not None and float(security_delta) < -max_sec_reg:
        violations.append(
            f"Security pillar regressed by {abs(float(security_delta)):.2f} (limit: {max_sec_reg:.2f})."
        )

    if base_rubric and head_rubric and base_rubric != head_rubric:
        warnings.append(f"Rubric mismatch: {base_rubric} vs {head_rubric}.")

    if not violations:
        if warnings:
            return ("WARNING", warnings)
        return ("PASS", ["All configured RepoScope quality gate checks passed."])

    reasons = violations + warnings
    if mode == "PASS":
        return ("WARNING", reasons)
    if mode == "WARNING":
        return ("WARNING", reasons)
    return ("FAIL", reasons)


def format_pr_summary_comment(
    repo_full_name: str,
    pr_number: int,
    head_sha: str,
    gate_outcome: str,
    reasons: List[str],
    summary: Dict[str, Any],
) -> str:
    """Build deterministic idempotent Markdown PR comment owned by RepoScope."""
    badge = {
        "PASS": "PASS",
        "WARNING": "WARNING",
        "FAIL": "FAIL",
        "ERROR": "INCOMPLETE",
    }.get(gate_outcome, gate_outcome)

    lines = [
        BOT_COMMENT_MARKER,
        f"## RepoScope PR Quality Gate — **{badge}**",
        "",
        f"- **Repository:** `{repo_full_name}` (#{pr_number})",
        f"- **Commit:** `{head_sha[:10]}`",
        f"- **Head Score:** `{summary.get('head_score', 'N/A')}/10`",
        f"- **Score Delta:** `{summary.get('score_delta', 'N/A')}`",
        f"- **New Findings:** Critical `{summary.get('new_critical_findings', 0)}` | High `{summary.get('new_high_findings', 0)}` | Resolved `{summary.get('resolved_findings', 0)}`",
        "",
        "### Gate Findings",
    ]
    for r in reasons:
        lines.append(f"- {r}")
    lines.append("")
    lines.append("_Generated automatically by RepoScope static analysis (zero remote code execution)._")
    return "\n".join(lines)


class GitHubChecksPublisher:
    """Publishes check runs via the official GitHub Checks API when configured."""

    def __init__(self, token: Optional[str] = None, api_base_url: Optional[str] = None):
        self.token = token or settings.GITHUB_TOKEN
        self.api_base_url = (api_base_url or settings.GITHUB_API_BASE_URL).rstrip("/")

    @property
    def is_configured(self) -> bool:
        return bool(self.token)

    def _conclusion(self, gate_outcome: str) -> str:
        return {
            "PASS": "success",
            "WARNING": "neutral",
            "FAIL": "failure",
            "ERROR": "action_required",
        }.get(gate_outcome, "neutral")

    async def publish_check_run(
        self,
        repo_full_name: str,
        head_sha: str,
        gate_outcome: str,
        title: str,
        summary_md: str,
        existing_check_run_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Create or update a GitHub check run; gracefully no-ops if credentials missing."""
        if not self.is_configured:
            logger.info("GitHub Checks publish skipped for %s@%s (no token configured).", repo_full_name, head_sha[:7])
            return {"published": False, "reason": "GitHub App/token credentials not configured", "check_run_id": None}

        headers = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        payload = {
            "name": "RepoScope Quality Gate",
            "head_sha": head_sha,
            "status": "completed",
            "conclusion": self._conclusion(gate_outcome),
            "output": {
                "title": title[:255],
                "summary": summary_md[:60000],
            },
        }
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                if existing_check_run_id:
                    url = f"{self.api_base_url}/repos/{repo_full_name}/check-runs/{existing_check_run_id}"
                    resp = await client.patch(url, headers=headers, json=payload)
                else:
                    url = f"{self.api_base_url}/repos/{repo_full_name}/check-runs"
                    resp = await client.post(url, headers=headers, json=payload)
                if resp.status_code in {200, 201}:
                    data = resp.json()
                    return {"published": True, "check_run_id": data.get("id"), "html_url": data.get("html_url")}
                logger.warning("GitHub Checks API returned %s for %s", resp.status_code, repo_full_name)
                return {"published": False, "reason": f"GitHub API HTTP {resp.status_code}", "check_run_id": None}
        except Exception as exc:
            logger.warning("GitHub Checks publish failed for %s: %s", repo_full_name, exc)
            return {"published": False, "reason": str(exc), "check_run_id": None}

    async def upsert_pr_comment(
        self,
        repo_full_name: str,
        pr_number: int,
        body: str,
        existing_comment_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Create or update a single bot-owned PR summary comment (deduplicated via marker)."""
        if not self.is_configured:
            return {"posted": False, "comment_id": existing_comment_id, "reason": "No token configured"}

        headers = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                comment_id = existing_comment_id
                if not comment_id:
                    list_url = f"{self.api_base_url}/repos/{repo_full_name}/issues/{pr_number}/comments"
                    lresp = await client.get(list_url, headers=headers, params={"per_page": 50})
                    if lresp.status_code == 200:
                        for c in lresp.json():
                            if BOT_COMMENT_MARKER in (c.get("body") or ""):
                                comment_id = c.get("id")
                                break

                if comment_id:
                    patch_url = f"{self.api_base_url}/repos/{repo_full_name}/issues/comments/{comment_id}"
                    resp = await client.patch(patch_url, headers=headers, json={"body": body})
                else:
                    post_url = f"{self.api_base_url}/repos/{repo_full_name}/issues/{pr_number}/comments"
                    resp = await client.post(post_url, headers=headers, json={"body": body})

                if resp.status_code in {200, 201}:
                    return {"posted": True, "comment_id": resp.json().get("id")}
                return {"posted": False, "comment_id": comment_id, "reason": f"HTTP {resp.status_code}"}
        except Exception as exc:
            logger.warning("PR comment upsert failed: %s", exc)
            return {"posted": False, "comment_id": existing_comment_id, "reason": str(exc)}
