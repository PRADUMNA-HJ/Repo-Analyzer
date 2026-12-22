"""Evidence-backed findings API endpoints."""
import math
from typing import Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.analysis.findings.finding_models import FindingStatus, Severity
from app.analysis.findings.registry import default_registry
from app.auth.access import verify_evaluation_access
from app.auth.dependencies import get_optional_current_user, require_role
from app.core.config import settings
from app.db.session import get_db
from app.models.audit import AuditRecord
from app.models.evaluation import Evaluation
from app.models.intelligence import AnalysisFinding
from app.models.user import User
from app.schemas.intelligence import (
    AnalysisFindingResponse,
    FindingRuleSchema,
    FindingStatusUpdateRequest,
    FindingsListResponse,
    FindingsSummaryResponse,
)
from app.utils.safe_github_url import build_safe_github_source_url

router = APIRouter(tags=["Findings Engine"])

_SEVERITY_ORDER = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1, "INFO": 0}


def _to_finding_response(
    f: AnalysisFinding,
    repo_url_map: Dict[str, str],
    ref: Optional[str],
) -> AnalysisFindingResponse:
    repo_url = repo_url_map.get((f.repository_name or "").lower()) or (
        next(iter(repo_url_map.values()), None)
    )
    source_url = build_safe_github_source_url(repo_url, ref, f.file_path, f.start_line, f.end_line)
    return AnalysisFindingResponse(
        id=f.id,
        analysis_id=f.analysis_id,
        project_id=f.project_id,
        repository_name=f.repository_name,
        rule_id=f.rule_id,
        title=f.title,
        description=f.description,
        category=f.category,
        pillar=f.pillar,
        severity=f.severity,
        confidence=f.confidence,
        file_path=f.file_path,
        start_line=f.start_line,
        end_line=f.end_line,
        symbol_name=f.symbol_name,
        evidence_summary=f.evidence_summary,
        redacted_excerpt=f.redacted_excerpt,
        recommendation=f.recommendation,
        remediation_guidance=f.remediation_guidance,
        status=f.status,
        fingerprint=f.fingerprint,
        metadata_json=f.metadata_json,
        source_url=source_url,
        created_at=f.created_at.isoformat() if f.created_at else "",
    )


@router.get("/findings/rules", response_model=List[FindingRuleSchema])
async def list_finding_rules() -> List[FindingRuleSchema]:
    """Return metadata for all registered deterministic static analysis rules."""
    return [FindingRuleSchema(**meta) for meta in default_registry.export_metadata(settings.RULESET_VERSION)]


@router.get("/analyses/{analysis_id}/findings", response_model=FindingsListResponse)
async def list_analysis_findings(
    analysis_id: str,
    severity: Optional[str] = Query(None, description="Filter by severity (CRITICAL, HIGH, MEDIUM, LOW, INFO)"),
    pillar: Optional[str] = Query(None, description="Filter by 8-pillar rubric ID"),
    category: Optional[str] = Query(None, description="Filter by finding category"),
    finding_status: Optional[str] = Query(None, alias="status", description="Filter by status"),
    file_path: Optional[str] = Query(None, description="Substring match on file path"),
    repository: Optional[str] = Query(None, description="Filter by repository name"),
    q: Optional[str] = Query(None, description="Search title, description, rule ID, or file path"),
    sort_by: str = Query("severity", description="severity | created_at | file_path | rule_id"),
    sort_order: str = Query("desc", description="asc | desc"),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> FindingsListResponse:
    """List, search, filter, and paginate evidence-backed findings for an analysis snapshot."""
    ev_res = await db.execute(
        select(Evaluation).where(Evaluation.id == analysis_id).options(selectinload(Evaluation.projects))
    )
    evaluation = ev_res.scalar_one_or_none()
    if not evaluation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Analysis '{analysis_id}' not found.")

    await verify_evaluation_access(db, evaluation, current_user)

    repo_url_map = {p.name.lower(): p.repo_url for p in (evaluation.projects or [])}
    ref = evaluation.commit_sha or evaluation.branch or "main"

    # Build filtered query
    stmt = select(AnalysisFinding).where(AnalysisFinding.analysis_id == analysis_id)
    if severity:
        stmt = stmt.where(AnalysisFinding.severity == severity.upper())
    if pillar:
        stmt = stmt.where(AnalysisFinding.pillar == pillar.lower())
    if category:
        stmt = stmt.where(AnalysisFinding.category == category.lower())
    if finding_status:
        stmt = stmt.where(AnalysisFinding.status == finding_status.upper())
    if file_path:
        stmt = stmt.where(func.lower(AnalysisFinding.file_path).like(f"%{file_path.lower().strip()}%"))
    if repository:
        stmt = stmt.where(func.lower(AnalysisFinding.repository_name) == repository.lower().strip())
    if q:
        term = f"%{q.lower().strip()}%"
        stmt = stmt.where(
            or_(
                func.lower(AnalysisFinding.title).like(term),
                func.lower(AnalysisFinding.description).like(term),
                func.lower(AnalysisFinding.rule_id).like(term),
                func.lower(AnalysisFinding.file_path).like(term),
                func.lower(AnalysisFinding.evidence_summary).like(term),
            )
        )

    # Full summary counts across all findings of this analysis
    all_res = await db.execute(
        select(AnalysisFinding.severity, AnalysisFinding.pillar, AnalysisFinding.status).where(
            AnalysisFinding.analysis_id == analysis_id
        )
    )
    by_sev = {s.value: 0 for s in Severity}
    by_pillar: Dict[str, int] = {}
    by_status = {st.value: 0 for st in FindingStatus}
    total_all = 0
    for r_sev, r_pillar, r_status in all_res.all():
        total_all += 1
        by_sev[r_sev] = by_sev.get(r_sev, 0) + 1
        by_pillar[r_pillar] = by_pillar.get(r_pillar, 0) + 1
        by_status[r_status] = by_status.get(r_status, 0) + 1

    # Sorting & pagination
    if sort_by == "severity":
        items_res = await db.execute(stmt)
        all_filtered = list(items_res.scalars().all())
        reverse = sort_order.lower() != "asc"
        all_filtered.sort(key=lambda x: (_SEVERITY_ORDER.get(x.severity, 0), x.rule_id), reverse=reverse)
        total_filtered = len(all_filtered)
        start = (page - 1) * page_size
        page_items = all_filtered[start:start + page_size]
    else:
        col_map = {
            "created_at": AnalysisFinding.created_at,
            "file_path": AnalysisFinding.file_path,
            "rule_id": AnalysisFinding.rule_id,
        }
        order_col = col_map.get(sort_by, AnalysisFinding.created_at)
        order_expr = asc(order_col) if sort_order.lower() == "asc" else desc(order_col)
        count_res = await db.execute(select(func.count()).select_from(stmt.subquery()))
        total_filtered = count_res.scalar_one() or 0
        page_res = await db.execute(stmt.order_by(order_expr).offset((page - 1) * page_size).limit(page_size))
        page_items = list(page_res.scalars().all())

    return FindingsListResponse(
        analysis_id=analysis_id,
        items=[_to_finding_response(item, repo_url_map, ref) for item in page_items],
        total=total_filtered,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total_filtered / page_size)) if total_filtered else 1,
        summary=FindingsSummaryResponse(
            total=total_all,
            by_severity=by_sev,
            by_pillar=by_pillar,
            by_status=by_status,
        ),
        ruleset_version=evaluation.ruleset_version,
    )


@router.get("/analyses/{analysis_id}/findings/{finding_id}", response_model=AnalysisFindingResponse)
async def get_finding_detail(
    analysis_id: str,
    finding_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> AnalysisFindingResponse:
    """Return full evidence details for a single finding."""
    ev_res = await db.execute(
        select(Evaluation).where(Evaluation.id == analysis_id).options(selectinload(Evaluation.projects))
    )
    evaluation = ev_res.scalar_one_or_none()
    if not evaluation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis not found.")

    await verify_evaluation_access(db, evaluation, current_user)

    res = await db.execute(
        select(AnalysisFinding).where(
            AnalysisFinding.analysis_id == analysis_id,
            AnalysisFinding.id == finding_id,
        )
    )
    finding = res.scalar_one_or_none()
    if not finding:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Finding not found.")

    repo_url_map = {p.name.lower(): p.repo_url for p in (evaluation.projects or [])}
    ref = evaluation.commit_sha or evaluation.branch or "main"
    return _to_finding_response(finding, repo_url_map, ref)


@router.patch("/analyses/{analysis_id}/findings/{finding_id}/status", response_model=AnalysisFindingResponse)
async def update_finding_status(
    analysis_id: str,
    finding_id: str,
    payload: FindingStatusUpdateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(["FACULTY", "ADMIN", "REVIEWER"])),
) -> AnalysisFindingResponse:
    """Update a finding's review status with RBAC and audit trail logging."""
    new_status = payload.status.strip().upper()
    valid = {s.value for s in FindingStatus}
    if new_status not in valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Invalid status '{payload.status}'. Must be one of {sorted(valid)}.",
        )

    ev_res = await db.execute(
        select(Evaluation).where(Evaluation.id == analysis_id).options(selectinload(Evaluation.projects))
    )
    evaluation = ev_res.scalar_one_or_none()
    if not evaluation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis not found.")

    res = await db.execute(
        select(AnalysisFinding).where(
            AnalysisFinding.analysis_id == analysis_id,
            AnalysisFinding.id == finding_id,
        )
    )
    finding = res.scalar_one_or_none()
    if not finding:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Finding not found.")

    old_status = finding.status
    finding.status = new_status
    db.add(AuditRecord(
        evaluation_id=analysis_id,
        user_id=current_user.id,
        action="FINDING_STATUS_UPDATED",
        details={
            "finding_id": finding.id,
            "rule_id": finding.rule_id,
            "from_status": old_status,
            "to_status": new_status,
        },
        ip_address=request.client.host if request.client else None,
    ))
    await db.commit()
    await db.refresh(finding)

    repo_url_map = {p.name.lower(): p.repo_url for p in (evaluation.projects or [])}
    ref = evaluation.commit_sha or evaluation.branch or "main"
    return _to_finding_response(finding, repo_url_map, ref)
