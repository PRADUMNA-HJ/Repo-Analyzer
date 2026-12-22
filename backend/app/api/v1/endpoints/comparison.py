"""Analysis snapshot and comparison API endpoints."""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access import verify_evaluation_access
from app.auth.dependencies import get_optional_current_user
from app.db.session import get_db
from app.models.evaluation import Evaluation
from app.models.intelligence import AnalysisFinding
from app.models.user import User
from app.schemas.intelligence import (
    AnalysisComparisonResponse,
    SnapshotMetadataResponse,
)
from app.services.comparison_service import ComparisonService

router = APIRouter(tags=["Snapshots & Comparison"])


@router.get("/analyses/compare", response_model=AnalysisComparisonResponse)
async def compare_analyses(
    from_id: str = Query(..., alias="from", description="Baseline/previous analysis ID"),
    to_id: str = Query(..., alias="to", description="Latest/target analysis ID"),
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> AnalysisComparisonResponse:
    """Compare two persisted analysis snapshots for score, finding, and architecture diffs."""
    # Verify access on both snapshots before running diff
    res = await db.execute(select(Evaluation).where(Evaluation.id.in_([from_id, to_id])))
    found = {ev.id: ev for ev in res.scalars().all()}
    if from_id not in found:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Baseline snapshot '{from_id}' not found.")
    if to_id not in found:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Target snapshot '{to_id}' not found.")

    await verify_evaluation_access(db, found[from_id], current_user)
    await verify_evaluation_access(db, found[to_id], current_user)

    comparison, err = await ComparisonService.compare(db, from_id, to_id)
    if err or not comparison:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=err or "Comparison failed.")
    return comparison


@router.get("/analyses/snapshots", response_model=List[SnapshotMetadataResponse])
async def list_snapshots(
    repository: Optional[str] = Query(None, description="Filter by target identifier substring"),
    min_score: Optional[float] = Query(None, ge=0.0, le=10.0),
    max_score: Optional[float] = Query(None, ge=0.0, le=10.0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> List[SnapshotMetadataResponse]:
    """List persisted analysis snapshots accessible to the current caller."""
    stmt = select(Evaluation)
    if repository:
        stmt = stmt.where(func.lower(Evaluation.target_identifier).like(f"%{repository.lower().strip()}%"))
    if min_score is not None:
        stmt = stmt.where(Evaluation.overall_score >= min_score)
    if max_score is not None:
        stmt = stmt.where(Evaluation.overall_score <= max_score)

    # Students only see their own + public/demo snapshots
    if not current_user:
        stmt = stmt.where((Evaluation.created_by_user_id.is_(None)) | (Evaluation.is_demo.is_(True)))
    elif current_user.role == "STUDENT":
        stmt = stmt.where(
            (Evaluation.created_by_user_id == current_user.id)
            | (Evaluation.created_by_user_id.is_(None))
            | (Evaluation.is_demo.is_(True))
        )

    stmt = stmt.order_by(desc(Evaluation.evaluation_date)).limit(limit)
    evals = list((await db.execute(stmt)).scalars().all())
    if not evals:
        return []

    eval_ids = [e.id for e in evals]
    fc_res = await db.execute(
        select(AnalysisFinding.analysis_id, func.count(AnalysisFinding.id))
        .where(AnalysisFinding.analysis_id.in_(eval_ids))
        .group_by(AnalysisFinding.analysis_id)
    )
    finding_counts = {aid: cnt for aid, cnt in fc_res.all()}

    return [
        SnapshotMetadataResponse(
            analysis_id=ev.id,
            target_type=ev.target_type,
            target_identifier=ev.target_identifier,
            is_demo=ev.is_demo,
            branch=ev.branch,
            commit_sha=ev.commit_sha,
            analyzer_version=ev.analyzer_version or "3.1.0",
            rubric_version=ev.rubric_version or ev.methodology_version or "2.1.0",
            ruleset_version=ev.ruleset_version or "1.0.0",
            overall_score=ev.overall_score,
            total_repositories_found=ev.total_repositories_found,
            evaluation_date=ev.evaluation_date.isoformat() if ev.evaluation_date else "",
            job_status=ev.job_status or "COMPLETED",
            finding_count=finding_counts.get(ev.id, 0),
            architecture_summary=ev.architecture_summary,
        )
        for ev in evals
    ]


@router.get("/analyses/{analysis_id}/snapshot", response_model=SnapshotMetadataResponse)
async def get_snapshot_metadata(
    analysis_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> SnapshotMetadataResponse:
    """Return immutable revision and version metadata for a single snapshot."""
    ev = await db.get(Evaluation, analysis_id)
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Snapshot '{analysis_id}' not found.")

    await verify_evaluation_access(db, ev, current_user)

    cnt_res = await db.execute(
        select(func.count(AnalysisFinding.id)).where(AnalysisFinding.analysis_id == analysis_id)
    )
    fc = cnt_res.scalar_one() or 0

    return SnapshotMetadataResponse(
        analysis_id=ev.id,
        target_type=ev.target_type,
        target_identifier=ev.target_identifier,
        is_demo=ev.is_demo,
        branch=ev.branch,
        commit_sha=ev.commit_sha,
        analyzer_version=ev.analyzer_version or "3.1.0",
        rubric_version=ev.rubric_version or ev.methodology_version or "2.1.0",
        ruleset_version=ev.ruleset_version or "1.0.0",
        overall_score=ev.overall_score,
        total_repositories_found=ev.total_repositories_found,
        evaluation_date=ev.evaluation_date.isoformat() if ev.evaluation_date else "",
        job_status=ev.job_status or "COMPLETED",
        finding_count=fc,
        architecture_summary=ev.architecture_summary,
    )
