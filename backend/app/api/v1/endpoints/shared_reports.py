"""Shareable Public Project Intelligence & Evaluation Reports API (Part 3)."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.findings.redaction import redact_secrets
from app.auth.access import verify_evaluation_access
from app.auth.dependencies import get_current_user, get_optional_current_user
from app.core.config import settings
from app.db.session import get_db
from app.models.evaluation import Evaluation
from app.models.intelligence import AnalysisFinding
from app.models.part3 import ShareableReport
from app.models.project import EvaluatedProject
from app.models.review_note import ReviewNote
from app.models.user import User
from app.utils.rate_limiter import SlidingWindowRateLimiter, get_client_rate_key

router = APIRouter(tags=["Shareable Reports"])

_public_report_limiter = SlidingWindowRateLimiter(
    max_requests=settings.PUBLIC_REPORT_RATE_LIMIT_PER_MINUTE,
    window_seconds=60,
)

DEFAULT_VISIBLE_SECTIONS = {
    "overview": True,
    "scores": True,
    "projects": True,
    "tech_stack": True,
    "findings": False,
    "architecture": False,
    "recommendations": True,
    "reviewer_comments": False,
}


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _generate_share_token() -> tuple[str, str, str]:
    raw = secrets.token_urlsafe(32)
    return raw, _hash_token(raw), raw[:8]


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _share_url(raw_token: str) -> str:
    return f"{settings.PUBLIC_REPORT_BASE_URL.rstrip('/')}/shared/{raw_token}"


def _serialize_report_meta(r: ShareableReport, raw_token: Optional[str] = None) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    exp = _ensure_utc(r.expires_at)
    rev = _ensure_utc(r.revoked_at)
    status_label = "ACTIVE"
    if rev:
        status_label = "REVOKED"
    elif exp and now > exp:
        status_label = "EXPIRED"

    out: Dict[str, Any] = {
        "id": r.id,
        "token_prefix": r.token_prefix,
        "analysis_id": r.analysis_id,
        "hackathon_submission_id": r.hackathon_submission_id,
        "title": r.title,
        "visibility": r.visibility,
        "visible_sections": r.visible_sections_json or DEFAULT_VISIBLE_SECTIONS,
        "selected_finding_ids": r.selected_finding_ids_json or [],
        "include_reviewer_comments": bool(r.include_reviewer_comments),
        "commit_sha": r.commit_sha,
        "rubric_version": r.rubric_version,
        "report_version": r.report_version,
        "status": status_label,
        "expires_at": exp.isoformat() if exp else None,
        "revoked_at": rev.isoformat() if rev else None,
        "access_count": r.access_count,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }
    if raw_token:
        out["share_token"] = raw_token
        out["share_url"] = _share_url(raw_token)
    return out


class CreateShareReportRequest(BaseModel):
    analysis_id: str
    title: Optional[str] = None
    hackathon_submission_id: Optional[str] = None
    visibility: str = "LINK_ONLY"  # PUBLIC | LINK_ONLY
    visible_sections: Optional[Dict[str, bool]] = None
    selected_finding_ids: List[str] = Field(default_factory=list)
    include_reviewer_comments: bool = False
    expiry_days: Optional[int] = Field(default=None, ge=1, le=365)


@router.post("/reports/share", status_code=status.HTTP_201_CREATED)
async def create_shareable_report(
    payload: CreateShareReportRequest,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    ev_res = await db.execute(select(Evaluation).where(Evaluation.id == payload.analysis_id))
    ev = ev_res.scalar_one_or_none()
    if not ev:
        raise HTTPException(status_code=404, detail="Evaluation snapshot not found.")

    await verify_evaluation_access(db, ev, current_user)

    sections = dict(DEFAULT_VISIBLE_SECTIONS)
    if payload.visible_sections:
        for k, v in payload.visible_sections.items():
            if k in sections:
                sections[k] = bool(v)
    # Confidential reviewer comments require explicit opt-in
    include_comments = bool(payload.include_reviewer_comments) and bool(sections.get("reviewer_comments", False))
    sections["reviewer_comments"] = include_comments

    raw_token, token_hash, token_prefix = _generate_share_token()
    days = payload.expiry_days if payload.expiry_days is not None else settings.PUBLIC_REPORT_DEFAULT_EXPIRY_DAYS
    expires_at = datetime.now(timezone.utc) + timedelta(days=days) if days and days > 0 else None

    prev_ver_res = await db.execute(
        select(ShareableReport.report_version)
        .where(ShareableReport.analysis_id == ev.id)
        .order_by(ShareableReport.report_version.desc())
        .limit(1)
    )
    prev_ver = prev_ver_res.scalar_one_or_none() or 0

    report = ShareableReport(
        token_hash=token_hash,
        token_prefix=token_prefix,
        analysis_id=ev.id,
        hackathon_submission_id=payload.hackathon_submission_id,
        owner_user_id=current_user.id if current_user else None,
        title=(payload.title or f"RepoScope Report — {ev.target_identifier}")[:255],
        visibility=payload.visibility if payload.visibility in {"PUBLIC", "LINK_ONLY"} else "LINK_ONLY",
        visible_sections_json=sections,
        selected_finding_ids_json=payload.selected_finding_ids,
        include_reviewer_comments=include_comments,
        commit_sha=ev.commit_sha,
        rubric_version=ev.rubric_version or settings.RUBRIC_VERSION,
        report_version=prev_ver + 1,
        expires_at=expires_at,
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)
    return _serialize_report_meta(report, raw_token=raw_token)


@router.get("/reports/mine")
async def list_my_shared_reports(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    stmt = select(ShareableReport).order_by(ShareableReport.created_at.desc())
    if current_user.role not in {"ADMIN", "FACULTY"}:
        stmt = stmt.where(ShareableReport.owner_user_id == current_user.id)
    res = await db.execute(stmt.limit(100))
    return {"reports": [_serialize_report_meta(r) for r in res.scalars().all()]}


@router.post("/reports/{report_id}/revoke")
async def revoke_shared_report(
    report_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    res = await db.execute(select(ShareableReport).where(ShareableReport.id == report_id))
    report = res.scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=404, detail="Shared report not found.")
    if current_user.role not in {"ADMIN", "FACULTY"} and report.owner_user_id != current_user.id:
        raise HTTPException(status_code=403, detail="You do not have permission to revoke this report.")
    report.revoked_at = datetime.now(timezone.utc)
    await db.commit()
    return _serialize_report_meta(report)


@router.post("/reports/{report_id}/regenerate")
async def regenerate_shared_report_token(
    report_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    res = await db.execute(select(ShareableReport).where(ShareableReport.id == report_id))
    report = res.scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=404, detail="Shared report not found.")
    if current_user.role not in {"ADMIN", "FACULTY"} and report.owner_user_id != current_user.id:
        raise HTTPException(status_code=403, detail="You do not have permission to regenerate this report token.")

    raw_token, token_hash, token_prefix = _generate_share_token()
    report.token_hash = token_hash
    report.token_prefix = token_prefix
    report.revoked_at = None
    report.report_version += 1
    await db.commit()
    await db.refresh(report)
    return _serialize_report_meta(report, raw_token=raw_token)


@router.get("/shared/{token}")
async def get_public_shared_report(
    token: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Public read-only report endpoint (NO authentication required).

    Strictly filters output to configured visible sections and redacts secrets.
    """
    rate_key = get_client_rate_key(request.client.host if request.client else None, None)
    _public_report_limiter.check(rate_key, label="public shared reports")

    token_hash = _hash_token(token.strip())
    res = await db.execute(select(ShareableReport).where(ShareableReport.token_hash == token_hash))
    report = res.scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=404, detail="Shared report link is invalid or does not exist.")

    now = datetime.now(timezone.utc)
    if report.revoked_at:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="This shared report link has been revoked.")
    exp = _ensure_utc(report.expires_at)
    if exp and now > exp:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="This shared report link has expired.")

    ev_res = await db.execute(select(Evaluation).where(Evaluation.id == report.analysis_id))
    ev = ev_res.scalar_one_or_none()
    if not ev:
        raise HTTPException(status_code=404, detail="Underlying evaluation snapshot is no longer available.")

    report.access_count += 1
    await db.commit()

    sections = report.visible_sections_json or DEFAULT_VISIBLE_SECTIONS
    response: Dict[str, Any] = {
        "title": report.title,
        "report_version": report.report_version,
        "rubric_version": report.rubric_version,
        "analyzer_version": ev.analyzer_version,
        "commit_sha": report.commit_sha or ev.commit_sha,
        "branch": ev.branch,
        "evaluation_date": ev.evaluation_date.isoformat() if ev.evaluation_date else None,
        "is_demo": ev.is_demo,
        "visible_sections": sections,
        "expires_at": exp.isoformat() if exp else None,
    }

    if sections.get("overview", True):
        response["overview"] = {
            "target_type": ev.target_type,
            "target_identifier": ev.target_identifier,
            "total_repositories_found": ev.total_repositories_found,
            "overall_score": ev.overall_score,
            "disclaimer": ev.disclaimer,
        }

    if sections.get("scores", True) or sections.get("projects", True) or sections.get("tech_stack", True) or sections.get("recommendations", True):
        p_res = await db.execute(
            select(EvaluatedProject)
            .where(EvaluatedProject.evaluation_id == ev.id)
            .order_by(EvaluatedProject.rank.asc())
        )
        projects_out = []
        for p in p_res.scalars().all():
            item: Dict[str, Any] = {
                "name": p.display_name or p.name,
                "repo_url": p.repo_url,
                "rank": p.rank,
                "overall_score": p.overall_score,
                "primary_language": p.primary_language,
            }
            if sections.get("projects", True):
                item["description"] = redact_secrets(p.description or "")
                item["summary"] = redact_secrets(p.summary or "")
                item["stars"] = p.stars
                item["forks"] = p.forks
                item["confidence_label"] = p.confidence_label
                item["strengths"] = [redact_secrets(s) for s in (p.strengths or [])]
                item["weaknesses"] = [redact_secrets(w) for w in (p.weaknesses or [])]
            if sections.get("scores", True):
                item["criteria_breakdown"] = p.criteria_breakdown or []
            if sections.get("tech_stack", True):
                item["tech_stack"] = p.tech_stack or []
                item["language_breakdown"] = p.language_breakdown or []
            if sections.get("recommendations", True):
                item["recommendations"] = [redact_secrets(rc) for rc in (p.recommendations or [])]
            projects_out.append(item)
        response["projects"] = projects_out

    if sections.get("architecture", False):
        response["architecture_summary"] = ev.architecture_summary

    if sections.get("findings", False):
        f_stmt = select(AnalysisFinding).where(AnalysisFinding.analysis_id == ev.id)
        selected_ids = report.selected_finding_ids_json or []
        if selected_ids:
            f_stmt = f_stmt.where(AnalysisFinding.id.in_(selected_ids))
        f_res = await db.execute(f_stmt.limit(100))
        response["findings"] = [
            {
                "rule_id": f.rule_id,
                "title": redact_secrets(f.title),
                "category": f.category,
                "pillar": f.pillar,
                "severity": f.severity,
                "confidence": f.confidence,
                "file_path": f.file_path,
                "start_line": f.start_line,
                "evidence_summary": redact_secrets(f.evidence_summary),
                "recommendation": redact_secrets(f.recommendation),
            }
            for f in f_res.scalars().all()
        ]

    # Strictly gated: confidential reviewer comments are excluded unless explicitly enabled
    if report.include_reviewer_comments and sections.get("reviewer_comments", False):
        rn_res = await db.execute(
            select(ReviewNote).where(ReviewNote.evaluation_id == ev.id).order_by(ReviewNote.created_at.desc())
        )
        response["reviewer_comments"] = [
            {
                "verdict": n.accreditation_verdict,
                "comment": redact_secrets(n.overall_comment),
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in rn_res.scalars().all()
        ]

    return response
