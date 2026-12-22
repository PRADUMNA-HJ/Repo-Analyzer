"""Intelligent Improvement Planner API endpoints."""
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth.access import verify_evaluation_access
from app.auth.dependencies import get_optional_current_user
from app.core.config import settings
from app.db.session import get_db
from app.improvement_planner.planner_service import (
    ImprovementPlannerService,
    VALID_PRIORITIES,
    VALID_TASK_STATUSES,
)
from app.improvement_planner.verification_service import TaskVerificationService
from app.models.evaluation import Evaluation
from app.models.part2 import ImprovementPlan, ImprovementTask, TaskActivity
from app.models.user import User
from app.utils.rate_limiter import SlidingWindowRateLimiter, get_client_rate_key

router = APIRouter(tags=["Improvement Planner"])
_plan_limiter = SlidingWindowRateLimiter(max_requests=settings.SCAN_RATE_LIMIT_PER_MINUTE, window_seconds=60)


class CreatePlanRequest(BaseModel):
    analysis_id: str
    strategy: str = Field(default="FULL", description="FULL | TOP_PRIORITY | SECURITY_FIRST | MAINTAINABILITY | DOCUMENTATION | TESTING | CUSTOM")
    title: Optional[str] = None
    selected_finding_ids: Optional[List[str]] = None


class CreateCustomTaskRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=255)
    description: str = Field(default="")
    priority: str = Field(default="MEDIUM")
    complexity: str = Field(default="MEDIUM")
    category: str = Field(default="custom")
    affected_files: List[str] = Field(default_factory=list)


class UpdateTaskRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=3, max_length=255)
    description: Optional[str] = None
    priority: Optional[str] = None
    complexity: Optional[str] = None
    status: Optional[str] = None
    position: Optional[int] = Field(None, ge=0)
    user_notes: Optional[str] = None


class VerifyTaskRequest(BaseModel):
    target_analysis_id: str


def _serialize_task(t: ImprovementTask) -> Dict[str, Any]:
    return {
        "id": t.id,
        "plan_id": t.plan_id,
        "analysis_id": t.analysis_id,
        "repository_name": t.repository_name,
        "title": t.title,
        "description": t.description,
        "problem_explanation": t.problem_explanation,
        "proposed_solution": t.proposed_solution,
        "affected_files": t.affected_files or [],
        "source_references": t.source_references or [],
        "priority": t.priority,
        "priority_score": t.priority_score,
        "priority_reasoning": t.priority_reasoning,
        "complexity": t.complexity,
        "category": t.category,
        "prerequisites": t.prerequisites or [],
        "steps": t.steps or [],
        "acceptance_criteria": t.acceptance_criteria or [],
        "verification_instructions": t.verification_instructions,
        "status": t.status,
        "user_edited": t.user_edited,
        "user_notes": t.user_notes,
        "position": t.position,
        "linked_finding_count": len(t.finding_links or []),
        "activities": [
            {"id": a.id, "action": a.action, "details": a.details, "created_at": a.created_at.isoformat()}
            for a in (t.activities or [])[:15]
        ],
        "verifications": [
            {
                "id": v.id,
                "verified_against_analysis_id": v.verified_against_analysis_id,
                "outcome": v.outcome,
                "details": v.details,
                "created_at": v.created_at.isoformat(),
            }
            for v in (t.verifications or [])[:10]
        ],
        "created_at": t.created_at.isoformat(),
        "updated_at": t.updated_at.isoformat(),
    }


def _serialize_plan(plan: ImprovementPlan) -> Dict[str, Any]:
    return {
        "id": plan.id,
        "analysis_id": plan.analysis_id,
        "repository_name": plan.repository_name,
        "title": plan.title,
        "strategy": plan.strategy,
        "description": plan.description,
        "created_at": plan.created_at.isoformat(),
        "updated_at": plan.updated_at.isoformat(),
        "progress": ImprovementPlannerService.compute_progress(plan),
        "tasks": [_serialize_task(t) for t in (plan.tasks or [])],
    }


@router.post("/improvement-plans", status_code=status.HTTP_201_CREATED)
async def create_improvement_plan(
    payload: CreatePlanRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> Dict[str, Any]:
    key = get_client_rate_key(request.client.host if request.client else None, current_user.id if current_user else None)
    _plan_limiter.check(key, "improvement plan generation")

    ev = await db.get(Evaluation, payload.analysis_id)
    if not ev:
        raise HTTPException(status_code=404, detail=f"Analysis '{payload.analysis_id}' not found.")
    await verify_evaluation_access(db, ev, current_user)

    plan = await ImprovementPlannerService.create_plan(
        db=db,
        analysis_id=payload.analysis_id,
        strategy=payload.strategy,
        title=payload.title,
        selected_finding_ids=payload.selected_finding_ids,
        created_by_user_id=current_user.id if current_user else None,
    )
    return _serialize_plan(plan)


@router.get("/improvement-plans")
async def list_improvement_plans(
    analysis_id: Optional[str] = Query(None),
    repository: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> List[Dict[str, Any]]:
    stmt = select(ImprovementPlan).options(
        selectinload(ImprovementPlan.tasks).selectinload(ImprovementTask.finding_links),
        selectinload(ImprovementPlan.tasks).selectinload(ImprovementTask.activities),
        selectinload(ImprovementPlan.tasks).selectinload(ImprovementTask.verifications),
    )
    if analysis_id:
        stmt = stmt.where(ImprovementPlan.analysis_id == analysis_id)
    if repository:
        stmt = stmt.where(ImprovementPlan.repository_name.ilike(f"%{repository.strip()}%"))
    stmt = stmt.order_by(desc(ImprovementPlan.created_at)).limit(50)
    plans = list((await db.execute(stmt)).scalars().all())
    return [_serialize_plan(p) for p in plans]


@router.get("/improvement-plans/{plan_id}")
async def get_improvement_plan(
    plan_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> Dict[str, Any]:
    res = await db.execute(
        select(ImprovementPlan)
        .where(ImprovementPlan.id == plan_id)
        .options(
            selectinload(ImprovementPlan.tasks).selectinload(ImprovementTask.finding_links),
            selectinload(ImprovementPlan.tasks).selectinload(ImprovementTask.activities),
            selectinload(ImprovementPlan.tasks).selectinload(ImprovementTask.verifications),
        )
    )
    plan = res.scalar_one_or_none()
    if not plan:
        raise HTTPException(status_code=404, detail="Improvement plan not found.")
    ev = await db.get(Evaluation, plan.analysis_id)
    if ev:
        await verify_evaluation_access(db, ev, current_user)
    return _serialize_plan(plan)


@router.get("/improvement-plans/{plan_id}/progress")
async def get_plan_progress(
    plan_id: str,
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    res = await db.execute(
        select(ImprovementPlan).where(ImprovementPlan.id == plan_id).options(selectinload(ImprovementPlan.tasks))
    )
    plan = res.scalar_one_or_none()
    if not plan:
        raise HTTPException(status_code=404, detail="Improvement plan not found.")
    return ImprovementPlannerService.compute_progress(plan)


@router.post("/improvement-plans/{plan_id}/tasks", status_code=status.HTTP_201_CREATED)
async def add_custom_task(
    plan_id: str,
    payload: CreateCustomTaskRequest,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> Dict[str, Any]:
    plan = await db.get(ImprovementPlan, plan_id)
    if not plan:
        raise HTTPException(status_code=404, detail="Improvement plan not found.")

    prio = payload.priority.upper() if payload.priority.upper() in VALID_PRIORITIES else "MEDIUM"
    task = ImprovementTask(
        plan_id=plan.id,
        analysis_id=plan.analysis_id,
        repository_name=plan.repository_name,
        title=payload.title.strip(),
        description=payload.description.strip(),
        problem_explanation=payload.description.strip(),
        proposed_solution="Custom developer action item.",
        affected_files=payload.affected_files,
        source_references=[],
        priority=prio,
        priority_score={"CRITICAL": 85.0, "HIGH": 65.0, "MEDIUM": 40.0, "LOW": 15.0}.get(prio, 40.0),
        priority_reasoning=f"Manually assigned {prio} priority by user.",
        complexity=payload.complexity.upper() if payload.complexity.upper() in {"SMALL", "MEDIUM", "LARGE", "UNKNOWN"} else "MEDIUM",
        category=payload.category.lower(),
        status="TODO",
        user_edited=True,
        position=999,
    )
    db.add(task)
    await db.flush()
    db.add(TaskActivity(
        task_id=task.id,
        user_id=current_user.id if current_user else None,
        action="CUSTOM_TASK_CREATED",
        details={"title": task.title},
    ))
    await db.commit()
    refreshed = await db.execute(
        select(ImprovementTask)
        .where(ImprovementTask.id == task.id)
        .options(
            selectinload(ImprovementTask.finding_links),
            selectinload(ImprovementTask.activities),
            selectinload(ImprovementTask.verifications),
        )
    )
    return _serialize_task(refreshed.scalar_one())


@router.patch("/improvement-tasks/{task_id}")
async def update_improvement_task(
    task_id: str,
    payload: UpdateTaskRequest,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> Dict[str, Any]:
    res = await db.execute(
        select(ImprovementTask)
        .where(ImprovementTask.id == task_id)
        .options(
            selectinload(ImprovementTask.finding_links),
            selectinload(ImprovementTask.activities),
            selectinload(ImprovementTask.verifications),
        )
    )
    task = res.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Improvement task not found.")

    changes: Dict[str, Any] = {}
    if payload.status is not None:
        new_st = payload.status.upper()
        if new_st not in VALID_TASK_STATUSES:
            raise HTTPException(status_code=422, detail=f"Invalid status '{payload.status}'.")
        changes["status"] = {"from": task.status, "to": new_st}
        task.status = new_st
    if payload.priority is not None:
        new_pr = payload.priority.upper()
        if new_pr not in VALID_PRIORITIES:
            raise HTTPException(status_code=422, detail=f"Invalid priority '{payload.priority}'.")
        changes["priority"] = {"from": task.priority, "to": new_pr}
        task.priority = new_pr
        task.user_edited = True
    if payload.title is not None:
        task.title = payload.title.strip()
        task.user_edited = True
        changes["title"] = task.title
    if payload.description is not None:
        task.description = payload.description
        task.user_edited = True
        changes["description_updated"] = True
    if payload.complexity is not None:
        task.complexity = payload.complexity.upper()
        task.user_edited = True
    if payload.position is not None:
        task.position = payload.position
    if payload.user_notes is not None:
        task.user_notes = payload.user_notes
        task.user_edited = True
        changes["notes_updated"] = True

    if changes:
        db.add(TaskActivity(
            task_id=task.id,
            user_id=current_user.id if current_user else None,
            action="TASK_UPDATED",
            details=changes,
        ))
    await db.commit()
    refreshed = await db.execute(
        select(ImprovementTask)
        .where(ImprovementTask.id == task.id)
        .options(
            selectinload(ImprovementTask.finding_links),
            selectinload(ImprovementTask.activities),
            selectinload(ImprovementTask.verifications),
        )
    )
    return _serialize_task(refreshed.scalar_one())


@router.post("/improvement-tasks/{task_id}/verify")
async def verify_improvement_task(
    task_id: str,
    payload: VerifyTaskRequest,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> Dict[str, Any]:
    verification, err = await TaskVerificationService.verify_task(
        db=db,
        task_id=task_id,
        target_analysis_id=payload.target_analysis_id,
        actor_user_id=current_user.id if current_user else None,
    )
    if err or not verification:
        raise HTTPException(status_code=400, detail=err or "Verification failed.")
    return {
        "id": verification.id,
        "task_id": verification.task_id,
        "verified_against_analysis_id": verification.verified_against_analysis_id,
        "outcome": verification.outcome,
        "details": verification.details,
        "created_at": verification.created_at.isoformat(),
    }
