"""GitHub Pull Request Quality Gate API endpoints (Part 3)."""
import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_optional_current_user, require_role
from app.core.config import settings
from app.db.session import get_db
from app.models.part3 import (
    GitHubInstallation,
    GitHubWebhookDelivery,
    PullRequestAnalysis,
    PullRequestRecord,
    QualityGatePolicy,
)
from app.models.user import User
from app.services.github_pr_gate import (
    GitHubChecksPublisher,
    evaluate_quality_gate,
    format_pr_summary_comment,
    verify_github_webhook_signature,
)

router = APIRouter(tags=["PR Quality Gate"])


# =====================================================================
# Schemas
# =====================================================================

class PolicyUpsertRequest(BaseModel):
    scope: str = "PLATFORM"  # PLATFORM | REPOSITORY
    repository_full_name: Optional[str] = None
    min_score: float = Field(default=6.0, ge=0.0, le=10.0)
    max_new_high_findings: int = Field(default=0, ge=0)
    block_new_critical: bool = True
    max_security_regression: float = Field(default=0.5, ge=0.0, le=10.0)
    mode: str = "WARNING"  # PASS | WARNING | BLOCKING
    require_completed_analysis: bool = True


class ActionsReportRequest(BaseModel):
    repository_full_name: str
    pr_number: int = Field(..., ge=1)
    title: str = ""
    author_login: Optional[str] = None
    base_branch: str = "main"
    base_sha: str
    head_branch: str
    head_sha: str
    is_fork: bool = False
    head_score: Optional[float] = None
    base_score: Optional[float] = None
    score_delta: Optional[float] = None
    security_score_delta: Optional[float] = None
    new_critical_findings: int = 0
    new_high_findings: int = 0
    resolved_findings: int = 0
    base_rubric_version: Optional[str] = None
    head_rubric_version: Optional[str] = None
    analysis_error: Optional[str] = None
    head_analysis_id: Optional[str] = None
    base_analysis_id: Optional[str] = None


# =====================================================================
# Helpers
# =====================================================================

def _serialize_policy(p: QualityGatePolicy) -> Dict[str, Any]:
    return {
        "id": p.id,
        "scope": p.scope,
        "repository_full_name": p.repository_full_name,
        "min_score": p.min_score,
        "max_new_high_findings": p.max_new_high_findings,
        "block_new_critical": p.block_new_critical,
        "max_security_regression": p.max_security_regression,
        "mode": p.mode,
        "require_completed_analysis": p.require_completed_analysis,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


def _default_policy_dict() -> Dict[str, Any]:
    return {
        "id": None,
        "scope": "PLATFORM",
        "repository_full_name": None,
        "min_score": 6.0,
        "max_new_high_findings": 0,
        "block_new_critical": True,
        "max_security_regression": 0.5,
        "mode": settings.PR_QUALITY_GATE_DEFAULT_MODE,
        "require_completed_analysis": True,
    }


async def _resolve_policy(db: AsyncSession, repo_full_name: Optional[str] = None) -> Dict[str, Any]:
    if repo_full_name:
        r_res = await db.execute(
            select(QualityGatePolicy).where(
                QualityGatePolicy.scope == "REPOSITORY",
                QualityGatePolicy.repository_full_name == repo_full_name,
            )
        )
        repo_p = r_res.scalar_one_or_none()
        if repo_p:
            return _serialize_policy(repo_p)

    p_res = await db.execute(select(QualityGatePolicy).where(QualityGatePolicy.scope == "PLATFORM").limit(1))
    plat_p = p_res.scalar_one_or_none()
    if plat_p:
        return _serialize_policy(plat_p)
    return _default_policy_dict()


async def _mark_older_analyses_stale(db: AsyncSession, pr_id: str, latest_head_sha: str) -> None:
    await db.execute(
        update(PullRequestAnalysis)
        .where(
            PullRequestAnalysis.pull_request_id == pr_id,
            PullRequestAnalysis.head_sha != latest_head_sha,
            PullRequestAnalysis.is_stale == False,  # noqa: E712
        )
        .values(is_stale=True)
    )


async def _record_pr_evaluation(
    db: AsyncSession,
    repo_full_name: str,
    pr_number: int,
    title: str,
    author_login: Optional[str],
    base_branch: str,
    base_sha: str,
    head_branch: str,
    head_sha: str,
    is_fork: bool,
    pr_state: str,
    summary: Dict[str, Any],
    base_analysis_id: Optional[str] = None,
    head_analysis_id: Optional[str] = None,
    publish_to_github: bool = True,
) -> Dict[str, Any]:
    policy = await _resolve_policy(db, repo_full_name)
    outcome, reasons = evaluate_quality_gate(policy, summary)

    pr_res = await db.execute(
        select(PullRequestRecord).where(
            PullRequestRecord.repository_full_name == repo_full_name,
            PullRequestRecord.pr_number == pr_number,
        )
    )
    pr = pr_res.scalar_one_or_none()
    if not pr:
        pr = PullRequestRecord(
            repository_full_name=repo_full_name,
            pr_number=pr_number,
            title=title[:500],
            author_login=author_login,
            base_branch=base_branch,
            base_sha=base_sha,
            head_branch=head_branch,
            head_sha=head_sha,
            is_fork=is_fork,
            pr_state=pr_state,
            latest_gate_status=outcome,
        )
        db.add(pr)
        await db.flush()
    else:
        pr.title = title[:500] or pr.title
        pr.author_login = author_login or pr.author_login
        pr.base_branch = base_branch
        pr.base_sha = base_sha
        pr.head_branch = head_branch
        pr.head_sha = head_sha
        pr.is_fork = is_fork
        pr.pr_state = pr_state
        pr.latest_gate_status = outcome
        await _mark_older_analyses_stale(db, pr.id, head_sha)

    summary_with_reasons = {**summary, "reasons": reasons}
    analysis = PullRequestAnalysis(
        pull_request_id=pr.id,
        base_sha=base_sha,
        head_sha=head_sha,
        base_analysis_id=base_analysis_id,
        head_analysis_id=head_analysis_id,
        gate_outcome=outcome,
        policy_snapshot_json=policy,
        summary_json=summary_with_reasons,
        is_stale=False,
    )
    db.add(analysis)
    await db.flush()
    pr.latest_analysis_id = analysis.id

    check_result: Dict[str, Any] = {"published": False}
    comment_result: Dict[str, Any] = {"posted": False}
    if publish_to_github:
        publisher = GitHubChecksPublisher()
        comment_md = format_pr_summary_comment(repo_full_name, pr_number, head_sha, outcome, reasons, summary)
        check_result = await publisher.publish_check_run(
            repo_full_name,
            head_sha,
            outcome,
            title=f"RepoScope Gate: {outcome}",
            summary_md=comment_md,
        )
        if check_result.get("check_run_id"):
            analysis.check_run_id = check_result["check_run_id"]
        if not is_fork and publisher.is_configured:
            comment_result = await publisher.upsert_pr_comment(
                repo_full_name, pr_number, comment_md, existing_comment_id=pr.comment_id
            )
            if comment_result.get("comment_id"):
                pr.comment_id = comment_result["comment_id"]

    await db.commit()
    return {
        "pull_request_id": pr.id,
        "analysis_id": analysis.id,
        "repository_full_name": pr.repository_full_name,
        "pr_number": pr.pr_number,
        "head_sha": head_sha,
        "gate_outcome": outcome,
        "reasons": reasons,
        "policy_snapshot": policy,
        "check_publish": check_result,
        "comment_publish": comment_result,
    }


# =====================================================================
# Webhook Endpoint (Raw-Body HMAC-SHA256 + Delivery Deduplication)
# =====================================================================

@router.post("/integrations/github/webhooks")
async def receive_github_webhook(
    request: Request,
    x_hub_signature_256: Optional[str] = Header(default=None, alias="X-Hub-Signature-256"),
    x_github_event: str = Header(default="ping", alias="X-GitHub-Event"),
    x_github_delivery: Optional[str] = Header(default=None, alias="X-GitHub-Delivery"),
    db: AsyncSession = Depends(get_db),
):
    raw_body = await request.body()

    if not settings.GITHUB_WEBHOOK_SECRET:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GitHub webhook secret is not configured on the server.",
        )

    if not verify_github_webhook_signature(raw_body, x_hub_signature_256, settings.GITHUB_WEBHOOK_SECRET):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid X-Hub-Signature-256 webhook signature.",
        )

    delivery_id = (x_github_delivery or "").strip()
    if not delivery_id:
        raise HTTPException(status_code=400, detail="Missing X-GitHub-Delivery header.")

    dup_res = await db.execute(
        select(GitHubWebhookDelivery).where(GitHubWebhookDelivery.delivery_id == delivery_id)
    )
    if dup_res.scalar_one_or_none():
        return {"status": "duplicate", "delivery_id": delivery_id, "message": "Delivery already processed."}

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception:
        raise HTTPException(status_code=400, detail="Malformed JSON webhook payload.")

    repo_full_name = (payload.get("repository") or {}).get("full_name")
    action = payload.get("action")

    delivery = GitHubWebhookDelivery(
        delivery_id=delivery_id,
        event_type=x_github_event,
        action=action,
        repository_full_name=repo_full_name,
        status="PROCESSED",
        outcome_message="Accepted",
    )
    db.add(delivery)

    if x_github_event == "ping":
        delivery.outcome_message = "Pong"
        await db.commit()
        return {"status": "ok", "event": "ping", "delivery_id": delivery_id}

    if x_github_event == "installation":
        inst = payload.get("installation") or {}
        inst_id = inst.get("id")
        if inst_id:
            acc = inst.get("account") or {}
            existing_res = await db.execute(
                select(GitHubInstallation).where(GitHubInstallation.installation_id == int(inst_id))
            )
            existing = existing_res.scalar_one_or_none()
            repos = [r.get("full_name") for r in (payload.get("repositories") or []) if r.get("full_name")]
            if existing:
                existing.status = "DELETED" if action == "deleted" else "ACTIVE"
                if repos:
                    existing.repositories_json = repos
            else:
                db.add(GitHubInstallation(
                    installation_id=int(inst_id),
                    account_login=acc.get("login", "unknown"),
                    account_type=acc.get("type", "Organization"),
                    repositories_json=repos,
                    status="DELETED" if action == "deleted" else "ACTIVE",
                ))
        delivery.outcome_message = f"Installation event handled ({action})"
        await db.commit()
        return {"status": "ok", "event": "installation", "action": action, "delivery_id": delivery_id}

    if x_github_event == "pull_request":
        if action not in {"opened", "synchronize", "reopened", "closed"}:
            delivery.status = "IGNORED"
            delivery.outcome_message = f"Ignored PR action '{action}'"
            await db.commit()
            return {"status": "ignored", "action": action, "delivery_id": delivery_id}

        pr_data = payload.get("pull_request") or {}
        pr_number = pr_data.get("number")
        base = pr_data.get("base") or {}
        head = pr_data.get("head") or {}
        if not repo_full_name or not pr_number or not head.get("sha") or not base.get("sha"):
            delivery.status = "IGNORED"
            delivery.outcome_message = "Missing required pull_request fields"
            await db.commit()
            return {"status": "ignored", "delivery_id": delivery_id}

        is_fork = bool((head.get("repo") or {}).get("fork", False))
        pr_state = "closed" if action == "closed" else "open"

        if action == "closed":
            pr_res = await db.execute(
                select(PullRequestRecord).where(
                    PullRequestRecord.repository_full_name == repo_full_name,
                    PullRequestRecord.pr_number == int(pr_number),
                )
            )
            existing_pr = pr_res.scalar_one_or_none()
            if existing_pr:
                existing_pr.pr_state = "closed"
            delivery.outcome_message = "PR marked closed"
            await db.commit()
            return {"status": "ok", "event": "pull_request", "action": "closed", "delivery_id": delivery_id}

        result = await _record_pr_evaluation(
            db=db,
            repo_full_name=repo_full_name,
            pr_number=int(pr_number),
            title=pr_data.get("title", ""),
            author_login=(pr_data.get("user") or {}).get("login"),
            base_branch=base.get("ref", "main"),
            base_sha=base["sha"],
            head_branch=head.get("ref", "feature"),
            head_sha=head["sha"],
            is_fork=is_fork,
            pr_state=pr_state,
            summary={
                "source": "github_webhook",
                "action": action,
                "head_score": None,
                "new_critical_findings": 0,
                "new_high_findings": 0,
                "resolved_findings": 0,
            },
            publish_to_github=not is_fork,
        )
        return {"status": "ok", "event": "pull_request", "action": action, "delivery_id": delivery_id, "result": result}

    delivery.status = "IGNORED"
    delivery.outcome_message = f"Unsupported event '{x_github_event}'"
    await db.commit()
    return {"status": "ignored", "event": x_github_event, "delivery_id": delivery_id}


# =====================================================================
# GitHub Actions Integration Endpoint
# =====================================================================

@router.post("/integrations/github/actions-report")
async def submit_actions_pr_report(
    payload: ActionsReportRequest,
    request: Request,
    x_hub_signature_256: Optional[str] = Header(default=None, alias="X-Hub-Signature-256"),
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    if not settings.GITHUB_ACTIONS_ENABLED:
        raise HTTPException(status_code=503, detail="GitHub Actions integration is disabled.")

    # Require either valid webhook HMAC signature or ADMIN/FACULTY auth
    authorized = False
    if current_user and current_user.role in {"ADMIN", "FACULTY"}:
        authorized = True
    elif settings.GITHUB_WEBHOOK_SECRET and x_hub_signature_256:
        raw_body = await request.body()
        authorized = verify_github_webhook_signature(raw_body, x_hub_signature_256, settings.GITHUB_WEBHOOK_SECRET)

    if not authorized:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Valid webhook signature or ADMIN/FACULTY bearer token required.",
        )

    summary = {
        "source": "github_actions",
        "head_score": payload.head_score,
        "base_score": payload.base_score,
        "score_delta": payload.score_delta,
        "security_score_delta": payload.security_score_delta,
        "new_critical_findings": payload.new_critical_findings,
        "new_high_findings": payload.new_high_findings,
        "resolved_findings": payload.resolved_findings,
        "base_rubric_version": payload.base_rubric_version,
        "head_rubric_version": payload.head_rubric_version,
        "analysis_error": payload.analysis_error,
    }
    return await _record_pr_evaluation(
        db=db,
        repo_full_name=payload.repository_full_name,
        pr_number=payload.pr_number,
        title=payload.title,
        author_login=payload.author_login,
        base_branch=payload.base_branch,
        base_sha=payload.base_sha,
        head_branch=payload.head_branch,
        head_sha=payload.head_sha,
        is_fork=payload.is_fork,
        pr_state="open",
        summary=summary,
        base_analysis_id=payload.base_analysis_id,
        head_analysis_id=payload.head_analysis_id,
        publish_to_github=not payload.is_fork,
    )


# =====================================================================
# Policy Configuration (ADMIN / FACULTY only)
# =====================================================================

@router.get("/integrations/github/policy")
async def get_quality_gate_policy(
    repository: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    return await _resolve_policy(db, repository)


@router.put("/integrations/github/policy")
async def upsert_quality_gate_policy(
    payload: PolicyUpsertRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(["ADMIN", "FACULTY"])),
):
    scope = payload.scope.upper()
    if scope not in {"PLATFORM", "REPOSITORY"}:
        raise HTTPException(status_code=422, detail="scope must be PLATFORM or REPOSITORY.")
    mode = payload.mode.upper()
    if mode not in {"PASS", "WARNING", "BLOCKING"}:
        raise HTTPException(status_code=422, detail="mode must be PASS, WARNING, or BLOCKING.")
    if scope == "REPOSITORY" and not payload.repository_full_name:
        raise HTTPException(status_code=422, detail="repository_full_name is required for REPOSITORY scope.")

    if scope == "PLATFORM":
        res = await db.execute(select(QualityGatePolicy).where(QualityGatePolicy.scope == "PLATFORM").limit(1))
    else:
        res = await db.execute(
            select(QualityGatePolicy).where(
                QualityGatePolicy.scope == "REPOSITORY",
                QualityGatePolicy.repository_full_name == payload.repository_full_name,
            )
        )
    policy = res.scalar_one_or_none()
    if policy:
        policy.min_score = payload.min_score
        policy.max_new_high_findings = payload.max_new_high_findings
        policy.block_new_critical = payload.block_new_critical
        policy.max_security_regression = payload.max_security_regression
        policy.mode = mode
        policy.require_completed_analysis = payload.require_completed_analysis
    else:
        policy = QualityGatePolicy(
            scope=scope,
            repository_full_name=payload.repository_full_name if scope == "REPOSITORY" else None,
            min_score=payload.min_score,
            max_new_high_findings=payload.max_new_high_findings,
            block_new_critical=payload.block_new_critical,
            max_security_regression=payload.max_security_regression,
            mode=mode,
            require_completed_analysis=payload.require_completed_analysis,
        )
        db.add(policy)
    await db.commit()
    await db.refresh(policy)
    return _serialize_policy(policy)


# =====================================================================
# Pull Request Intelligence Queries
# =====================================================================

@router.get("/pull-requests")
async def list_pull_requests(
    repository: Optional[str] = Query(default=None),
    gate_status: Optional[str] = Query(default=None),
    pr_state: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(PullRequestRecord).order_by(PullRequestRecord.updated_at.desc())
    if repository:
        stmt = stmt.where(PullRequestRecord.repository_full_name == repository)
    if gate_status:
        stmt = stmt.where(PullRequestRecord.latest_gate_status == gate_status.upper())
    if pr_state:
        stmt = stmt.where(PullRequestRecord.pr_state == pr_state.lower())
    res = await db.execute(stmt.limit(100))
    items = []
    for pr in res.scalars().all():
        items.append({
            "id": pr.id,
            "repository_full_name": pr.repository_full_name,
            "pr_number": pr.pr_number,
            "title": pr.title,
            "author_login": pr.author_login,
            "base_branch": pr.base_branch,
            "base_sha": pr.base_sha,
            "head_branch": pr.head_branch,
            "head_sha": pr.head_sha,
            "is_fork": pr.is_fork,
            "pr_state": pr.pr_state,
            "latest_gate_status": pr.latest_gate_status,
            "latest_analysis_id": pr.latest_analysis_id,
            "updated_at": pr.updated_at.isoformat() if pr.updated_at else None,
        })
    return {"pull_requests": items, "total": len(items)}


@router.get("/pull-requests/{pr_id}")
async def get_pull_request_detail(
    pr_id: str,
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(PullRequestRecord).where(PullRequestRecord.id == pr_id))
    pr = res.scalar_one_or_none()
    if not pr:
        raise HTTPException(status_code=404, detail="Pull request record not found.")

    a_res = await db.execute(
        select(PullRequestAnalysis)
        .where(PullRequestAnalysis.pull_request_id == pr.id)
        .order_by(PullRequestAnalysis.created_at.desc())
    )
    analyses = [
        {
            "id": a.id,
            "base_sha": a.base_sha,
            "head_sha": a.head_sha,
            "base_analysis_id": a.base_analysis_id,
            "head_analysis_id": a.head_analysis_id,
            "gate_outcome": a.gate_outcome,
            "policy_snapshot": a.policy_snapshot_json,
            "summary": a.summary_json,
            "check_run_id": a.check_run_id,
            "is_stale": a.is_stale,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for a in a_res.scalars().all()
    ]
    return {
        "id": pr.id,
        "repository_full_name": pr.repository_full_name,
        "pr_number": pr.pr_number,
        "title": pr.title,
        "author_login": pr.author_login,
        "base_branch": pr.base_branch,
        "base_sha": pr.base_sha,
        "head_branch": pr.head_branch,
        "head_sha": pr.head_sha,
        "is_fork": pr.is_fork,
        "pr_state": pr.pr_state,
        "latest_gate_status": pr.latest_gate_status,
        "updated_at": pr.updated_at.isoformat() if pr.updated_at else None,
        "analyses": analyses,
    }
