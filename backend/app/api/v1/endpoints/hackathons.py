"""Hackathon Evaluation Workspace API endpoints (Part 3)."""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, get_optional_current_user, require_role
from app.db.session import get_db
from app.models.evaluation import Evaluation
from app.models.part3 import (
    EvaluationAuditLog,
    Hackathon,
    HackathonTeam,
    ProjectSubmission,
    PublishedResult,
    ReviewerAssignment,
    ReviewerEvaluation,
    SubmissionVersion,
    TeamMember,
)
from app.models.user import User
from app.services.hackathon_service import (
    DEFAULT_JUDGING_RUBRIC,
    HACKATHON_STATUSES,
    aggregate_submission_scores,
    assign_competition_ranks,
    compute_weighted_human_score,
    ensure_utc,
    fetch_technical_score,
    record_hackathon_audit,
    validate_hackathon_dates,
    validate_rubric,
    validate_safe_http_url,
)

router = APIRouter(prefix="/hackathons", tags=["Hackathons"])


# =====================================================================
# Request Schemas
# =====================================================================

class HackathonCreate(BaseModel):
    name: str = Field(..., min_length=3, max_length=255)
    description: str = ""
    theme: Optional[str] = None
    problem_statement: Optional[str] = None
    start_date: datetime
    end_date: datetime
    submission_start: Optional[datetime] = None
    submission_deadline: datetime
    evaluation_start: Optional[datetime] = None
    evaluation_deadline: Optional[datetime] = None
    publication_date: Optional[datetime] = None
    status: str = "DRAFT"
    is_public: bool = True
    max_team_size: int = Field(default=4, ge=1, le=20)
    allow_multi_team: bool = False
    blind_judging: bool = False
    rubric_version: str = "1.0.0"
    rubric_json: Optional[List[Dict[str, Any]]] = None
    submission_rules: Optional[str] = None
    composite_config_json: Optional[Dict[str, Any]] = None


class HackathonUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    theme: Optional[str] = None
    problem_statement: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    submission_start: Optional[datetime] = None
    submission_deadline: Optional[datetime] = None
    evaluation_start: Optional[datetime] = None
    evaluation_deadline: Optional[datetime] = None
    publication_date: Optional[datetime] = None
    is_public: Optional[bool] = None
    max_team_size: Optional[int] = Field(default=None, ge=1, le=20)
    allow_multi_team: Optional[bool] = None
    blind_judging: Optional[bool] = None
    rubric_version: Optional[str] = None
    rubric_json: Optional[List[Dict[str, Any]]] = None
    submission_rules: Optional[str] = None
    composite_config_json: Optional[Dict[str, Any]] = None


class StatusChangeRequest(BaseModel):
    status: str


class TeamCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    description: Optional[str] = None


class TeamMemberAdd(BaseModel):
    user_id: Optional[str] = None
    email: Optional[str] = None
    role: str = "MEMBER"


class SubmissionCreate(BaseModel):
    team_id: str
    project_name: str = Field(..., min_length=2, max_length=255)
    short_description: str = ""
    problem_statement: Optional[str] = None
    proposed_solution: Optional[str] = None
    innovation_description: Optional[str] = None
    tech_stack: List[str] = Field(default_factory=list)
    github_url: str
    live_demo_url: Optional[str] = None
    presentation_url: Optional[str] = None
    video_url: Optional[str] = None
    analysis_id: Optional[str] = None
    branch: Optional[str] = None
    commit_sha: Optional[str] = None


class SubmissionUpdate(BaseModel):
    project_name: Optional[str] = None
    short_description: Optional[str] = None
    problem_statement: Optional[str] = None
    proposed_solution: Optional[str] = None
    innovation_description: Optional[str] = None
    tech_stack: Optional[List[str]] = None
    github_url: Optional[str] = None
    live_demo_url: Optional[str] = None
    presentation_url: Optional[str] = None
    video_url: Optional[str] = None
    analysis_id: Optional[str] = None
    branch: Optional[str] = None
    commit_sha: Optional[str] = None
    organizer_extension_override: bool = False


class ReviewerAssignmentCreate(BaseModel):
    submission_id: str
    reviewer_user_id: str
    conflict_declared: bool = False


class ReviewerEvaluationRequest(BaseModel):
    criterion_scores: Dict[str, float] = Field(default_factory=dict)
    comments: Optional[str] = None
    strengths: Optional[str] = None
    weaknesses: Optional[str] = None
    recommendations: Optional[str] = None
    finalize: bool = False


class PublishResultsRequest(BaseModel):
    aggregation_method: str = "average"  # average | median
    awards: List[Dict[str, Any]] = Field(default_factory=list)


# =====================================================================
# Helpers
# =====================================================================

def _is_organizer_or_admin(user: User, hackathon: Hackathon) -> bool:
    if user.role == "ADMIN":
        return True
    if user.role == "FACULTY" and (hackathon.organizer_user_id == user.id or hackathon.organizer_user_id is None):
        return True
    return False


async def _get_hackathon_or_404(db: AsyncSession, hackathon_id: str) -> Hackathon:
    res = await db.execute(select(Hackathon).where(Hackathon.id == hackathon_id))
    hk = res.scalar_one_or_none()
    if not hk:
        raise HTTPException(status_code=404, detail="Hackathon not found.")
    return hk


def _serialize_hackathon(h: Hackathon) -> Dict[str, Any]:
    return {
        "id": h.id,
        "name": h.name,
        "description": h.description,
        "theme": h.theme,
        "problem_statement": h.problem_statement,
        "organizer_user_id": h.organizer_user_id,
        "start_date": h.start_date.isoformat() if h.start_date else None,
        "end_date": h.end_date.isoformat() if h.end_date else None,
        "submission_start": h.submission_start.isoformat() if h.submission_start else None,
        "submission_deadline": h.submission_deadline.isoformat() if h.submission_deadline else None,
        "evaluation_start": h.evaluation_start.isoformat() if h.evaluation_start else None,
        "evaluation_deadline": h.evaluation_deadline.isoformat() if h.evaluation_deadline else None,
        "publication_date": h.publication_date.isoformat() if h.publication_date else None,
        "status": h.status,
        "is_public": h.is_public,
        "max_team_size": h.max_team_size,
        "allow_multi_team": h.allow_multi_team,
        "blind_judging": h.blind_judging,
        "rubric_version": h.rubric_version,
        "rubric_json": h.rubric_json or [],
        "submission_rules": h.submission_rules,
        "composite_config_json": h.composite_config_json,
        "created_at": h.created_at.isoformat() if h.created_at else None,
        "updated_at": h.updated_at.isoformat() if h.updated_at else None,
    }


def _should_hide_team_identity(hackathon: Hackathon, current_user: Optional[User]) -> bool:
    if not hackathon.blind_judging:
        return False
    if hackathon.status in {"RESULTS_PUBLISHED", "ARCHIVED"}:
        return False
    if current_user and current_user.role in {"ADMIN", "FACULTY"} and _is_organizer_or_admin(current_user, hackathon):
        return False
    return True


async def _serialize_submission(
    db: AsyncSession,
    hackathon: Hackathon,
    sub: ProjectSubmission,
    current_user: Optional[User],
    include_versions: bool = False,
) -> Dict[str, Any]:
    hide_team = _should_hide_team_identity(hackathon, current_user)
    team_name = "Anonymous Team (Blind Judging)"
    if not hide_team:
        t_res = await db.execute(select(HackathonTeam.name).where(HackathonTeam.id == sub.team_id))
        team_name = t_res.scalar_one_or_none() or "Unknown Team"

    tech_score, rubric_ver = await fetch_technical_score(db, sub.latest_analysis_id)
    a_res = await db.execute(select(ReviewerAssignment).where(ReviewerAssignment.submission_id == sub.id))
    assignments = list(a_res.scalars().all())
    e_res = await db.execute(select(ReviewerEvaluation).where(ReviewerEvaluation.submission_id == sub.id))
    evaluations = list(e_res.scalars().all())
    agg = aggregate_submission_scores(hackathon, sub, assignments, evaluations, tech_score)

    data: Dict[str, Any] = {
        "id": sub.id,
        "hackathon_id": sub.hackathon_id,
        "team_id": None if hide_team else sub.team_id,
        "team_name": team_name,
        "blind_masked": hide_team,
        "project_name": sub.project_name,
        "short_description": sub.short_description,
        "problem_statement": sub.problem_statement,
        "proposed_solution": sub.proposed_solution,
        "innovation_description": sub.innovation_description,
        "tech_stack": sub.tech_stack or [],
        "github_url": sub.github_url,
        "live_demo_url": sub.live_demo_url,
        "presentation_url": sub.presentation_url,
        "video_url": sub.video_url,
        "current_version": sub.current_version,
        "status": sub.status,
        "latest_analysis_id": sub.latest_analysis_id,
        "latest_commit_sha": sub.latest_commit_sha,
        "latest_branch": sub.latest_branch,
        "technical_rubric_version": rubric_ver,
        "scores": agg,
        "created_at": sub.created_at.isoformat() if sub.created_at else None,
        "updated_at": sub.updated_at.isoformat() if sub.updated_at else None,
    }
    if include_versions:
        v_res = await db.execute(
            select(SubmissionVersion)
            .where(SubmissionVersion.submission_id == sub.id)
            .order_by(SubmissionVersion.version_number.desc())
        )
        data["versions"] = [
            {
                "id": v.id,
                "version_number": v.version_number,
                "github_url": v.github_url,
                "branch": v.branch,
                "commit_sha": v.commit_sha,
                "analysis_id": v.analysis_id,
                "project_snapshot_json": v.project_snapshot_json,
                "created_at": v.created_at.isoformat() if v.created_at else None,
            }
            for v in v_res.scalars().all()
        ]
    return data


# =====================================================================
# Organizer / Hackathon CRUD & Lifecycle
# =====================================================================

@router.get("/default-rubric")
async def get_default_rubric():
    return {"rubric_version": "1.0.0", "criteria": DEFAULT_JUDGING_RUBRIC}


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_hackathon(
    payload: HackathonCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(["ADMIN", "FACULTY"])),
):
    if payload.status not in HACKATHON_STATUSES:
        raise HTTPException(status_code=422, detail=f"Invalid status '{payload.status}'.")
    validate_hackathon_dates(
        payload.start_date,
        payload.end_date,
        payload.submission_deadline,
        payload.submission_start,
        payload.evaluation_start,
        payload.evaluation_deadline,
        payload.publication_date,
    )
    rubric = validate_rubric(payload.rubric_json if payload.rubric_json is not None else DEFAULT_JUDGING_RUBRIC)

    hk = Hackathon(
        name=payload.name.strip(),
        description=payload.description.strip(),
        theme=payload.theme,
        problem_statement=payload.problem_statement,
        organizer_user_id=current_user.id,
        start_date=ensure_utc(payload.start_date),
        end_date=ensure_utc(payload.end_date),
        submission_start=ensure_utc(payload.submission_start),
        submission_deadline=ensure_utc(payload.submission_deadline),
        evaluation_start=ensure_utc(payload.evaluation_start),
        evaluation_deadline=ensure_utc(payload.evaluation_deadline),
        publication_date=ensure_utc(payload.publication_date),
        status=payload.status,
        is_public=payload.is_public,
        max_team_size=payload.max_team_size,
        allow_multi_team=payload.allow_multi_team,
        blind_judging=payload.blind_judging,
        rubric_version=payload.rubric_version,
        rubric_json=rubric,
        submission_rules=payload.submission_rules,
        composite_config_json=payload.composite_config_json,
    )
    db.add(hk)
    await db.flush()
    await record_hackathon_audit(db, hk.id, "HACKATHON", hk.id, current_user.id, "CREATED", {"name": hk.name})
    await db.commit()
    await db.refresh(hk)
    return _serialize_hackathon(hk)


@router.get("")
async def list_hackathons(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    stmt = select(Hackathon).order_by(Hackathon.created_at.desc())
    if status_filter:
        stmt = stmt.where(Hackathon.status == status_filter)
    res = await db.execute(stmt)
    items = []
    for h in res.scalars().all():
        if not h.is_public and (not current_user or (current_user.role not in {"ADMIN", "FACULTY"} and h.organizer_user_id != current_user.id)):
            continue
        items.append(_serialize_hackathon(h))
    return {"hackathons": items, "total": len(items)}


@router.get("/{hackathon_id}")
async def get_hackathon(
    hackathon_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    hk = await _get_hackathon_or_404(db, hackathon_id)
    if not hk.is_public and (not current_user or (current_user.role not in {"ADMIN", "FACULTY"} and hk.organizer_user_id != current_user.id)):
        raise HTTPException(status_code=403, detail="This hackathon is private.")
    return _serialize_hackathon(hk)


@router.patch("/{hackathon_id}")
async def update_hackathon(
    hackathon_id: str,
    payload: HackathonUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(["ADMIN", "FACULTY"])),
):
    hk = await _get_hackathon_or_404(db, hackathon_id)
    if not _is_organizer_or_admin(current_user, hk):
        raise HTTPException(status_code=403, detail="Only the hackathon organizer or admin can modify settings.")

    data = payload.model_dump(exclude_unset=True)
    if "rubric_json" in data and data["rubric_json"] is not None:
        # Check if finalized reviews exist — require rubric_version bump to protect submitted evaluations
        ev_res = await db.execute(
            select(ReviewerEvaluation.id).where(ReviewerEvaluation.hackathon_id == hk.id).limit(1)
        )
        if ev_res.scalar_one_or_none() and data.get("rubric_version", hk.rubric_version) == hk.rubric_version:
            raise HTTPException(
                status_code=409,
                detail="Cannot overwrite rubric criteria after evaluations exist without incrementing rubric_version.",
            )
        hk.rubric_json = validate_rubric(data["rubric_json"])

    for field in [
        "name", "description", "theme", "problem_statement", "is_public",
        "max_team_size", "allow_multi_team", "blind_judging",
        "rubric_version", "submission_rules", "composite_config_json",
    ]:
        if field in data:
            setattr(hk, field, data[field])

    for df in [
        "start_date", "end_date", "submission_start", "submission_deadline",
        "evaluation_start", "evaluation_deadline", "publication_date",
    ]:
        if df in data:
            setattr(hk, df, ensure_utc(data[df]))

    validate_hackathon_dates(
        hk.start_date, hk.end_date, hk.submission_deadline,
        hk.submission_start, hk.evaluation_start, hk.evaluation_deadline, hk.publication_date,
    )
    await record_hackathon_audit(db, hk.id, "HACKATHON", hk.id, current_user.id, "UPDATED", {"fields": list(data.keys())})
    await db.commit()
    await db.refresh(hk)
    return _serialize_hackathon(hk)


@router.post("/{hackathon_id}/status")
async def change_hackathon_status(
    hackathon_id: str,
    payload: StatusChangeRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(["ADMIN", "FACULTY"])),
):
    hk = await _get_hackathon_or_404(db, hackathon_id)
    if not _is_organizer_or_admin(current_user, hk):
        raise HTTPException(status_code=403, detail="Only the organizer or admin can transition hackathon status.")
    if payload.status not in HACKATHON_STATUSES:
        raise HTTPException(status_code=422, detail=f"Invalid status '{payload.status}'.")
    prev = hk.status
    hk.status = payload.status
    await record_hackathon_audit(
        db, hk.id, "HACKATHON", hk.id, current_user.id, "STATUS_CHANGED",
        {"from": prev, "to": payload.status},
    )
    await db.commit()
    return _serialize_hackathon(hk)


# =====================================================================
# Teams & Membership
# =====================================================================

@router.post("/{hackathon_id}/teams", status_code=status.HTTP_201_CREATED)
async def create_team(
    hackathon_id: str,
    payload: TeamCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    hk = await _get_hackathon_or_404(db, hackathon_id)
    dup_name = await db.execute(
        select(HackathonTeam).where(HackathonTeam.hackathon_id == hk.id, HackathonTeam.name == payload.name.strip())
    )
    if dup_name.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="A team with this name already exists in the hackathon.")

    if not hk.allow_multi_team:
        existing_mem = await db.execute(
            select(TeamMember).where(TeamMember.hackathon_id == hk.id, TeamMember.user_id == current_user.id)
        )
        if existing_mem.scalar_one_or_none():
            raise HTTPException(status_code=409, detail="You are already a member of a team in this hackathon.")

    team = HackathonTeam(
        hackathon_id=hk.id,
        name=payload.name.strip(),
        description=payload.description,
        leader_user_id=current_user.id,
    )
    db.add(team)
    await db.flush()
    leader_member = TeamMember(
        team_id=team.id,
        hackathon_id=hk.id,
        user_id=current_user.id,
        role="LEADER",
        status="ACTIVE",
    )
    db.add(leader_member)
    await record_hackathon_audit(db, hk.id, "TEAM", team.id, current_user.id, "TEAM_CREATED", {"name": team.name})
    await db.commit()
    return {
        "id": team.id,
        "hackathon_id": hk.id,
        "name": team.name,
        "description": team.description,
        "leader_user_id": team.leader_user_id,
        "members": [{"user_id": current_user.id, "full_name": current_user.full_name, "role": "LEADER", "status": "ACTIVE"}],
    }


@router.get("/{hackathon_id}/teams")
async def list_teams(
    hackathon_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    hk = await _get_hackathon_or_404(db, hackathon_id)
    if _should_hide_team_identity(hk, current_user):
        return {"teams": [], "blind_masked": True, "message": "Team rosters are hidden during blind judging."}

    t_res = await db.execute(select(HackathonTeam).where(HackathonTeam.hackathon_id == hk.id).order_by(HackathonTeam.created_at.asc()))
    teams = []
    for t in t_res.scalars().all():
        m_res = await db.execute(
            select(TeamMember, User.full_name, User.role)
            .join(User, TeamMember.user_id == User.id)
            .where(TeamMember.team_id == t.id)
        )
        members = [
            {
                "user_id": m.user_id,
                "full_name": full_name,
                "role": m.role,
                "status": m.status,
            }
            for m, full_name, _ in m_res.all()
        ]
        teams.append({
            "id": t.id,
            "hackathon_id": t.hackathon_id,
            "name": t.name,
            "description": t.description,
            "leader_user_id": t.leader_user_id,
            "members": members,
            "member_count": len(members),
        })
    return {"teams": teams, "blind_masked": False}


@router.post("/{hackathon_id}/teams/{team_id}/members", status_code=status.HTTP_201_CREATED)
async def add_team_member(
    hackathon_id: str,
    team_id: str,
    payload: TeamMemberAdd,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    hk = await _get_hackathon_or_404(db, hackathon_id)
    t_res = await db.execute(select(HackathonTeam).where(HackathonTeam.id == team_id, HackathonTeam.hackathon_id == hk.id))
    team = t_res.scalar_one_or_none()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found in this hackathon.")

    if current_user.id != team.leader_user_id and not _is_organizer_or_admin(current_user, hk):
        raise HTTPException(status_code=403, detail="Only the team leader or organizer can add members.")

    now = datetime.now(timezone.utc)
    if now > ensure_utc(hk.submission_deadline) and not _is_organizer_or_admin(current_user, hk):
        raise HTTPException(status_code=403, detail="Team membership cannot be changed after the submission deadline.")

    target_user: Optional[User] = None
    if payload.user_id:
        u_res = await db.execute(select(User).where(User.id == payload.user_id))
        target_user = u_res.scalar_one_or_none()
    elif payload.email:
        u_res = await db.execute(select(User).where(User.email == payload.email.lower().strip()))
        target_user = u_res.scalar_one_or_none()
    if not target_user:
        raise HTTPException(status_code=404, detail="Target user not found.")

    cur_res = await db.execute(select(TeamMember).where(TeamMember.team_id == team.id))
    current_members = list(cur_res.scalars().all())
    if any(m.user_id == target_user.id for m in current_members):
        raise HTTPException(status_code=409, detail="User is already a member of this team.")
    if len(current_members) >= hk.max_team_size:
        raise HTTPException(status_code=409, detail=f"Team has reached maximum size of {hk.max_team_size}.")

    if not hk.allow_multi_team:
        other_mem = await db.execute(
            select(TeamMember).where(TeamMember.hackathon_id == hk.id, TeamMember.user_id == target_user.id)
        )
        if other_mem.scalar_one_or_none():
            raise HTTPException(status_code=409, detail="User is already registered with another team in this hackathon.")

    mem = TeamMember(
        team_id=team.id,
        hackathon_id=hk.id,
        user_id=target_user.id,
        role=payload.role if payload.role in {"LEADER", "MEMBER"} else "MEMBER",
        status="ACTIVE",
    )
    db.add(mem)
    await record_hackathon_audit(
        db, hk.id, "TEAM", team.id, current_user.id, "MEMBER_ADDED",
        {"member_user_id": target_user.id},
    )
    await db.commit()
    return {"team_id": team.id, "user_id": target_user.id, "full_name": target_user.full_name, "role": mem.role}


@router.delete("/{hackathon_id}/teams/{team_id}/members/{member_user_id}")
async def remove_team_member(
    hackathon_id: str,
    team_id: str,
    member_user_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    hk = await _get_hackathon_or_404(db, hackathon_id)
    t_res = await db.execute(select(HackathonTeam).where(HackathonTeam.id == team_id, HackathonTeam.hackathon_id == hk.id))
    team = t_res.scalar_one_or_none()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found.")
    if current_user.id != team.leader_user_id and not _is_organizer_or_admin(current_user, hk):
        raise HTTPException(status_code=403, detail="Only the team leader or organizer can remove members.")
    if datetime.now(timezone.utc) > ensure_utc(hk.submission_deadline) and not _is_organizer_or_admin(current_user, hk):
        raise HTTPException(status_code=403, detail="Team membership cannot be changed after the submission deadline.")
    if member_user_id == team.leader_user_id:
        raise HTTPException(status_code=409, detail="Cannot remove the team leader.")

    m_res = await db.execute(
        select(TeamMember).where(TeamMember.team_id == team.id, TeamMember.user_id == member_user_id)
    )
    mem = m_res.scalar_one_or_none()
    if not mem:
        raise HTTPException(status_code=404, detail="Member not found in team.")
    await db.delete(mem)
    await record_hackathon_audit(
        db, hk.id, "TEAM", team.id, current_user.id, "MEMBER_REMOVED",
        {"member_user_id": member_user_id},
    )
    await db.commit()
    return {"removed": True, "user_id": member_user_id}


# =====================================================================
# Project Submissions & Versioning
# =====================================================================

@router.post("/{hackathon_id}/submissions", status_code=status.HTTP_201_CREATED)
async def create_submission(
    hackathon_id: str,
    payload: SubmissionCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    hk = await _get_hackathon_or_404(db, hackathon_id)
    now = datetime.now(timezone.utc)
    if now > ensure_utc(hk.submission_deadline) and not _is_organizer_or_admin(current_user, hk):
        raise HTTPException(status_code=403, detail="Submission deadline has passed.")

    t_res = await db.execute(select(HackathonTeam).where(HackathonTeam.id == payload.team_id, HackathonTeam.hackathon_id == hk.id))
    team = t_res.scalar_one_or_none()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found in this hackathon.")

    mem_res = await db.execute(
        select(TeamMember).where(TeamMember.team_id == team.id, TeamMember.user_id == current_user.id)
    )
    if not mem_res.scalar_one_or_none() and not _is_organizer_or_admin(current_user, hk):
        raise HTTPException(status_code=403, detail="Only team members or organizers can submit for this team.")

    github_url = validate_safe_http_url(payload.github_url, "github_url", require_github=True)
    live_demo_url = validate_safe_http_url(payload.live_demo_url, "live_demo_url")
    presentation_url = validate_safe_http_url(payload.presentation_url, "presentation_url")
    video_url = validate_safe_http_url(payload.video_url, "video_url")

    branch = payload.branch
    commit_sha = payload.commit_sha
    if payload.analysis_id:
        ev_res = await db.execute(select(Evaluation).where(Evaluation.id == payload.analysis_id))
        ev = ev_res.scalar_one_or_none()
        if not ev:
            raise HTTPException(status_code=404, detail="Referenced RepoScope analysis_id not found.")
        branch = branch or ev.branch
        commit_sha = commit_sha or ev.commit_sha

    sub = ProjectSubmission(
        hackathon_id=hk.id,
        team_id=team.id,
        project_name=payload.project_name.strip(),
        short_description=payload.short_description.strip(),
        problem_statement=payload.problem_statement,
        proposed_solution=payload.proposed_solution,
        innovation_description=payload.innovation_description,
        tech_stack=payload.tech_stack,
        github_url=github_url,
        live_demo_url=live_demo_url,
        presentation_url=presentation_url,
        video_url=video_url,
        current_version=1,
        status="SUBMITTED",
        latest_analysis_id=payload.analysis_id,
        latest_commit_sha=commit_sha,
        latest_branch=branch,
    )
    db.add(sub)
    await db.flush()

    ver = SubmissionVersion(
        submission_id=sub.id,
        version_number=1,
        github_url=github_url,
        branch=branch,
        commit_sha=commit_sha,
        project_snapshot_json={
            "project_name": sub.project_name,
            "short_description": sub.short_description,
            "live_demo_url": live_demo_url,
            "presentation_url": presentation_url,
            "video_url": video_url,
            "tech_stack": payload.tech_stack,
        },
        analysis_id=payload.analysis_id,
        submitted_by_user_id=current_user.id,
    )
    db.add(ver)
    await record_hackathon_audit(
        db, hk.id, "SUBMISSION", sub.id, current_user.id, "SUBMISSION_CREATED",
        {"project_name": sub.project_name, "version": 1, "commit_sha": commit_sha},
    )
    await db.commit()
    return await _serialize_submission(db, hk, sub, current_user, include_versions=True)


@router.get("/{hackathon_id}/submissions")
async def list_submissions(
    hackathon_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    hk = await _get_hackathon_or_404(db, hackathon_id)
    res = await db.execute(
        select(ProjectSubmission)
        .where(ProjectSubmission.hackathon_id == hk.id)
        .order_by(ProjectSubmission.created_at.desc())
    )
    rows = []
    for sub in res.scalars().all():
        rows.append(await _serialize_submission(db, hk, sub, current_user))
    return {"submissions": rows, "total": len(rows), "blind_judging": _should_hide_team_identity(hk, current_user)}


@router.get("/{hackathon_id}/submissions/{submission_id}")
async def get_submission(
    hackathon_id: str,
    submission_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    hk = await _get_hackathon_or_404(db, hackathon_id)
    res = await db.execute(
        select(ProjectSubmission).where(ProjectSubmission.id == submission_id, ProjectSubmission.hackathon_id == hk.id)
    )
    sub = res.scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=404, detail="Submission not found.")
    return await _serialize_submission(db, hk, sub, current_user, include_versions=True)


@router.put("/{hackathon_id}/submissions/{submission_id}")
async def update_submission(
    hackathon_id: str,
    submission_id: str,
    payload: SubmissionUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    hk = await _get_hackathon_or_404(db, hackathon_id)
    res = await db.execute(
        select(ProjectSubmission).where(ProjectSubmission.id == submission_id, ProjectSubmission.hackathon_id == hk.id)
    )
    sub = res.scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=404, detail="Submission not found.")

    is_org = _is_organizer_or_admin(current_user, hk)
    mem_res = await db.execute(
        select(TeamMember).where(TeamMember.team_id == sub.team_id, TeamMember.user_id == current_user.id)
    )
    if not mem_res.scalar_one_or_none() and not is_org:
        raise HTTPException(status_code=403, detail="Only team members or organizers can update this submission.")

    now = datetime.now(timezone.utc)
    if now > ensure_utc(hk.submission_deadline) and not (is_org and payload.organizer_extension_override):
        raise HTTPException(
            status_code=403,
            detail="Submission deadline has passed. Organizer extension is required to modify this submission.",
        )

    data = payload.model_dump(exclude_unset=True, exclude={"organizer_extension_override"})
    if "github_url" in data and data["github_url"] is not None:
        sub.github_url = validate_safe_http_url(data["github_url"], "github_url", require_github=True)
    for uf in ["live_demo_url", "presentation_url", "video_url"]:
        if uf in data:
            setattr(sub, uf, validate_safe_http_url(data[uf], uf))
    for f in ["project_name", "short_description", "problem_statement", "proposed_solution", "innovation_description", "tech_stack"]:
        if f in data and data[f] is not None:
            setattr(sub, f, data[f])

    if "analysis_id" in data and data["analysis_id"]:
        ev_res = await db.execute(select(Evaluation).where(Evaluation.id == data["analysis_id"]))
        ev = ev_res.scalar_one_or_none()
        if not ev:
            raise HTTPException(status_code=404, detail="Referenced analysis_id not found.")
        sub.latest_analysis_id = ev.id
        sub.latest_branch = data.get("branch") or ev.branch
        sub.latest_commit_sha = data.get("commit_sha") or ev.commit_sha
    else:
        if "branch" in data:
            sub.latest_branch = data["branch"]
        if "commit_sha" in data:
            sub.latest_commit_sha = data["commit_sha"]

    sub.current_version += 1
    ver = SubmissionVersion(
        submission_id=sub.id,
        version_number=sub.current_version,
        github_url=sub.github_url,
        branch=sub.latest_branch,
        commit_sha=sub.latest_commit_sha,
        project_snapshot_json={
            "project_name": sub.project_name,
            "short_description": sub.short_description,
            "live_demo_url": sub.live_demo_url,
            "presentation_url": sub.presentation_url,
            "video_url": sub.video_url,
            "tech_stack": sub.tech_stack or [],
        },
        analysis_id=sub.latest_analysis_id,
        submitted_by_user_id=current_user.id,
    )
    db.add(ver)
    await record_hackathon_audit(
        db, hk.id, "SUBMISSION", sub.id, current_user.id, "SUBMISSION_UPDATED",
        {"version": sub.current_version, "commit_sha": sub.latest_commit_sha},
    )
    await db.commit()
    return await _serialize_submission(db, hk, sub, current_user, include_versions=True)


# =====================================================================
# Reviewer Assignments & Independent Evaluations
# =====================================================================

@router.post("/{hackathon_id}/assignments", status_code=status.HTTP_201_CREATED)
async def assign_reviewer(
    hackathon_id: str,
    payload: ReviewerAssignmentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(["ADMIN", "FACULTY"])),
):
    hk = await _get_hackathon_or_404(db, hackathon_id)
    if not _is_organizer_or_admin(current_user, hk):
        raise HTTPException(status_code=403, detail="Only organizers or admins can assign reviewers.")

    s_res = await db.execute(
        select(ProjectSubmission).where(ProjectSubmission.id == payload.submission_id, ProjectSubmission.hackathon_id == hk.id)
    )
    sub = s_res.scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=404, detail="Submission not found in this hackathon.")

    u_res = await db.execute(select(User).where(User.id == payload.reviewer_user_id))
    reviewer = u_res.scalar_one_or_none()
    if not reviewer:
        raise HTTPException(status_code=404, detail="Reviewer user not found.")

    # Prevent self-review if reviewer is on the submitting team
    tm_res = await db.execute(
        select(TeamMember).where(TeamMember.team_id == sub.team_id, TeamMember.user_id == reviewer.id)
    )
    if tm_res.scalar_one_or_none():
        raise HTTPException(
            status_code=409,
            detail="Self-review prevention: reviewer cannot be assigned to their own team's submission.",
        )

    dup = await db.execute(
        select(ReviewerAssignment).where(
            ReviewerAssignment.submission_id == sub.id,
            ReviewerAssignment.reviewer_user_id == reviewer.id,
        )
    )
    if dup.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Reviewer is already assigned to this submission.")

    assignment = ReviewerAssignment(
        hackathon_id=hk.id,
        submission_id=sub.id,
        reviewer_user_id=reviewer.id,
        status="CONFLICT" if payload.conflict_declared else "ASSIGNED",
        conflict_declared=payload.conflict_declared,
    )
    db.add(assignment)
    await db.flush()
    await record_hackathon_audit(
        db, hk.id, "ASSIGNMENT", assignment.id, current_user.id, "REVIEWER_ASSIGNED",
        {"submission_id": sub.id, "reviewer_user_id": reviewer.id, "conflict": payload.conflict_declared},
    )
    await db.commit()
    return {
        "id": assignment.id,
        "submission_id": assignment.submission_id,
        "reviewer_user_id": assignment.reviewer_user_id,
        "status": assignment.status,
        "conflict_declared": assignment.conflict_declared,
    }


@router.delete("/{hackathon_id}/assignments/{assignment_id}")
async def remove_assignment(
    hackathon_id: str,
    assignment_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(["ADMIN", "FACULTY"])),
):
    hk = await _get_hackathon_or_404(db, hackathon_id)
    if not _is_organizer_or_admin(current_user, hk):
        raise HTTPException(status_code=403, detail="Only organizers or admins can remove assignments.")
    res = await db.execute(
        select(ReviewerAssignment).where(ReviewerAssignment.id == assignment_id, ReviewerAssignment.hackathon_id == hk.id)
    )
    asn = res.scalar_one_or_none()
    if not asn:
        raise HTTPException(status_code=404, detail="Assignment not found.")
    await db.delete(asn)
    await record_hackathon_audit(db, hk.id, "ASSIGNMENT", assignment_id, current_user.id, "REVIEWER_UNASSIGNED", {})
    await db.commit()
    return {"deleted": True}


@router.get("/{hackathon_id}/my-assignments")
async def list_my_assignments(
    hackathon_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    hk = await _get_hackathon_or_404(db, hackathon_id)
    a_res = await db.execute(
        select(ReviewerAssignment).where(
            ReviewerAssignment.hackathon_id == hk.id,
            ReviewerAssignment.reviewer_user_id == current_user.id,
        )
    )
    items = []
    for a in a_res.scalars().all():
        s_res = await db.execute(select(ProjectSubmission).where(ProjectSubmission.id == a.submission_id))
        sub = s_res.scalar_one_or_none()
        if sub:
            items.append({
                "assignment_id": a.id,
                "status": a.status,
                "conflict_declared": a.conflict_declared,
                "submission": await _serialize_submission(db, hk, sub, current_user),
            })
    return {"assignments": items}


@router.post("/{hackathon_id}/submissions/{submission_id}/evaluations")
async def submit_reviewer_evaluation(
    hackathon_id: str,
    submission_id: str,
    payload: ReviewerEvaluationRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(["ADMIN", "FACULTY", "REVIEWER"])),
):
    hk = await _get_hackathon_or_404(db, hackathon_id)
    s_res = await db.execute(
        select(ProjectSubmission).where(ProjectSubmission.id == submission_id, ProjectSubmission.hackathon_id == hk.id)
    )
    sub = s_res.scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=404, detail="Submission not found.")

    # Self-review protection
    tm_res = await db.execute(
        select(TeamMember).where(TeamMember.team_id == sub.team_id, TeamMember.user_id == current_user.id)
    )
    if tm_res.scalar_one_or_none():
        raise HTTPException(status_code=403, detail="Self-review is prohibited for team members.")

    # Check conflict-of-interest on assignment if present
    a_res = await db.execute(
        select(ReviewerAssignment).where(
            ReviewerAssignment.submission_id == sub.id,
            ReviewerAssignment.reviewer_user_id == current_user.id,
        )
    )
    asn = a_res.scalar_one_or_none()
    if asn and asn.conflict_declared:
        raise HTTPException(status_code=403, detail="Cannot submit an evaluation when a conflict of interest is declared.")

    existing_res = await db.execute(
        select(ReviewerEvaluation).where(
            ReviewerEvaluation.submission_id == sub.id,
            ReviewerEvaluation.reviewer_user_id == current_user.id,
        )
    )
    existing = existing_res.scalar_one_or_none()
    if existing and existing.status == "FINALIZED":
        raise HTTPException(status_code=409, detail="Evaluation is already finalized and cannot be modified.")

    weighted = compute_weighted_human_score(hk.rubric_json or [], payload.criterion_scores, is_finalizing=payload.finalize)
    now = datetime.now(timezone.utc)

    if existing:
        existing.criterion_scores_json = dict(payload.criterion_scores)
        existing.weighted_score = weighted
        existing.comments = payload.comments
        existing.strengths = payload.strengths
        existing.weaknesses = payload.weaknesses
        existing.recommendations = payload.recommendations
        existing.rubric_version = hk.rubric_version
        if payload.finalize:
            existing.status = "FINALIZED"
            existing.finalized_at = now
        ev = existing
    else:
        ev = ReviewerEvaluation(
            hackathon_id=hk.id,
            submission_id=sub.id,
            reviewer_user_id=current_user.id,
            rubric_version=hk.rubric_version,
            criterion_scores_json=dict(payload.criterion_scores),
            weighted_score=weighted,
            comments=payload.comments,
            strengths=payload.strengths,
            weaknesses=payload.weaknesses,
            recommendations=payload.recommendations,
            status="FINALIZED" if payload.finalize else "DRAFT",
            finalized_at=now if payload.finalize else None,
        )
        db.add(ev)

    if asn and payload.finalize:
        asn.status = "COMPLETED"

    await db.flush()
    await record_hackathon_audit(
        db, hk.id, "REVIEWER_EVALUATION", ev.id, current_user.id,
        "EVALUATION_FINALIZED" if payload.finalize else "EVALUATION_DRAFT_SAVED",
        {"submission_id": sub.id, "weighted_score": weighted, "rubric_version": hk.rubric_version},
    )
    await db.commit()
    return {
        "id": ev.id,
        "submission_id": ev.submission_id,
        "reviewer_user_id": ev.reviewer_user_id,
        "rubric_version": ev.rubric_version,
        "criterion_scores": ev.criterion_scores_json,
        "weighted_score": ev.weighted_score,
        "comments": ev.comments,
        "strengths": ev.strengths,
        "weaknesses": ev.weaknesses,
        "recommendations": ev.recommendations,
        "status": ev.status,
        "finalized_at": ev.finalized_at.isoformat() if ev.finalized_at else None,
    }


@router.get("/{hackathon_id}/submissions/{submission_id}/evaluations")
async def list_submission_evaluations(
    hackathon_id: str,
    submission_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(["ADMIN", "FACULTY", "REVIEWER"])),
):
    hk = await _get_hackathon_or_404(db, hackathon_id)
    stmt = (
        select(ReviewerEvaluation, User.full_name)
        .join(User, ReviewerEvaluation.reviewer_user_id == User.id)
        .where(
            ReviewerEvaluation.hackathon_id == hk.id,
            ReviewerEvaluation.submission_id == submission_id,
        )
    )
    # Reviewers only see their own evaluations (prevent bias / peeking)
    if current_user.role == "REVIEWER" and not _is_organizer_or_admin(current_user, hk):
        stmt = stmt.where(ReviewerEvaluation.reviewer_user_id == current_user.id)

    res = await db.execute(stmt)
    return {
        "evaluations": [
            {
                "id": ev.id,
                "reviewer_user_id": ev.reviewer_user_id,
                "reviewer_name": full_name,
                "rubric_version": ev.rubric_version,
                "criterion_scores": ev.criterion_scores_json,
                "weighted_score": ev.weighted_score,
                "comments": ev.comments,
                "strengths": ev.strengths,
                "weaknesses": ev.weaknesses,
                "recommendations": ev.recommendations,
                "status": ev.status,
                "finalized_at": ev.finalized_at.isoformat() if ev.finalized_at else None,
            }
            for ev, full_name in res.all()
        ]
    }


# =====================================================================
# Leaderboard, Analytics, Publication & Audit Trail
# =====================================================================

async def _build_leaderboard_rows(
    db: AsyncSession,
    hk: Hackathon,
    current_user: Optional[User],
    aggregation_method: str = "average",
) -> List[Dict[str, Any]]:
    s_res = await db.execute(select(ProjectSubmission).where(ProjectSubmission.hackathon_id == hk.id))
    rows: List[Dict[str, Any]] = []
    hide_team = _should_hide_team_identity(hk, current_user)
    for sub in s_res.scalars().all():
        tech_score, _ = await fetch_technical_score(db, sub.latest_analysis_id)
        a_res = await db.execute(select(ReviewerAssignment).where(ReviewerAssignment.submission_id == sub.id))
        e_res = await db.execute(select(ReviewerEvaluation).where(ReviewerEvaluation.submission_id == sub.id))
        agg = aggregate_submission_scores(hk, sub, list(a_res.scalars().all()), list(e_res.scalars().all()), tech_score, aggregation_method)

        team_name = "Anonymous Team (Blind Judging)"
        if not hide_team:
            t_res = await db.execute(select(HackathonTeam.name).where(HackathonTeam.id == sub.team_id))
            team_name = t_res.scalar_one_or_none() or "Unknown Team"

        ranking_score = agg["composite_score"] if agg["composite_enabled"] and agg["composite_score"] is not None else agg["human_score"]
        rows.append({
            "submission_id": sub.id,
            "project_name": sub.project_name,
            "team_name": team_name,
            "github_url": sub.github_url,
            "commit_sha": sub.latest_commit_sha,
            "human_score": agg["human_score"],
            "technical_score": agg["technical_score"],
            "composite_score": agg["composite_score"],
            "ranking_score": ranking_score,
            "is_provisional": agg["is_provisional"],
            "status_label": agg["status_label"],
            "finalized_reviews": agg["finalized_reviews"],
            "assigned_reviewers": agg["assigned_reviewers"],
        })
    return assign_competition_ranks(rows, sort_key="ranking_score")


@router.get("/{hackathon_id}/leaderboard")
async def get_leaderboard(
    hackathon_id: str,
    aggregation: str = Query(default="average"),
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    hk = await _get_hackathon_or_404(db, hackathon_id)
    if hk.status != "RESULTS_PUBLISHED" and (not current_user or current_user.role not in {"ADMIN", "FACULTY"}):
        raise HTTPException(status_code=403, detail="Leaderboard is not publicly available until results are published.")
    ranked = await _build_leaderboard_rows(db, hk, current_user, aggregation_method=aggregation)
    return {
        "hackathon_id": hk.id,
        "status": hk.status,
        "published": hk.status == "RESULTS_PUBLISHED",
        "aggregation_method": aggregation,
        "rankings": ranked,
    }


@router.get("/{hackathon_id}/analytics")
async def get_hackathon_analytics(
    hackathon_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(["ADMIN", "FACULTY"])),
):
    hk = await _get_hackathon_or_404(db, hackathon_id)
    teams_res = await db.execute(select(HackathonTeam.id).where(HackathonTeam.hackathon_id == hk.id))
    subs_res = await db.execute(select(ProjectSubmission).where(ProjectSubmission.hackathon_id == hk.id))
    subs = list(subs_res.scalars().all())
    asns_res = await db.execute(select(ReviewerAssignment).where(ReviewerAssignment.hackathon_id == hk.id))
    asns = list(asns_res.scalars().all())
    evals_res = await db.execute(select(ReviewerEvaluation).where(ReviewerEvaluation.hackathon_id == hk.id))
    evals = list(evals_res.scalars().all())
    finalized = [e for e in evals if e.status == "FINALIZED"]
    return {
        "hackathon_id": hk.id,
        "status": hk.status,
        "total_teams": len(teams_res.all()),
        "total_submissions": len(subs),
        "submissions_with_analysis": len([s for s in subs if s.latest_analysis_id]),
        "total_assignments": len(asns),
        "finalized_evaluations": len(finalized),
        "draft_evaluations": len([e for e in evals if e.status == "DRAFT"]),
        "review_completion_pct": round((len(finalized) / len(asns)) * 100.0, 1) if asns else 0.0,
    }


@router.post("/{hackathon_id}/publish-results")
async def publish_results(
    hackathon_id: str,
    payload: PublishResultsRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(["ADMIN", "FACULTY"])),
):
    hk = await _get_hackathon_or_404(db, hackathon_id)
    if not _is_organizer_or_admin(current_user, hk):
        raise HTTPException(status_code=403, detail="Only organizers or admins can publish results.")

    ranked = await _build_leaderboard_rows(db, hk, current_user, aggregation_method=payload.aggregation_method)
    prev_res = await db.execute(
        select(PublishedResult.version_number)
        .where(PublishedResult.hackathon_id == hk.id)
        .order_by(PublishedResult.version_number.desc())
        .limit(1)
    )
    prev_ver = prev_res.scalar_one_or_none() or 0
    pub = PublishedResult(
        hackathon_id=hk.id,
        version_number=prev_ver + 1,
        rankings_json=ranked,
        awards_json=payload.awards,
        published_by_user_id=current_user.id,
    )
    hk.status = "RESULTS_PUBLISHED"
    hk.publication_date = datetime.now(timezone.utc)
    db.add(pub)
    await db.flush()
    await record_hackathon_audit(
        db, hk.id, "PUBLISHED_RESULT", pub.id, current_user.id, "RESULTS_PUBLISHED",
        {"version": pub.version_number, "submission_count": len(ranked)},
    )
    await db.commit()
    return {
        "id": pub.id,
        "hackathon_id": hk.id,
        "version_number": pub.version_number,
        "rankings": ranked,
        "awards": pub.awards_json,
        "published_at": pub.published_at.isoformat(),
    }


@router.get("/{hackathon_id}/audit")
async def list_hackathon_audit_logs(
    hackathon_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(["ADMIN", "FACULTY"])),
):
    hk = await _get_hackathon_or_404(db, hackathon_id)
    if not _is_organizer_or_admin(current_user, hk):
        raise HTTPException(status_code=403, detail="Only organizers or admins can view audit logs.")
    res = await db.execute(
        select(EvaluationAuditLog)
        .where(EvaluationAuditLog.hackathon_id == hk.id)
        .order_by(EvaluationAuditLog.created_at.desc())
        .limit(200)
    )
    return {
        "audit_logs": [
            {
                "id": log.id,
                "entity_type": log.entity_type,
                "entity_id": log.entity_id,
                "actor_user_id": log.actor_user_id,
                "action": log.action,
                "details": log.details_json,
                "created_at": log.created_at.isoformat(),
            }
            for log in res.scalars().all()
        ]
    }


@router.get("/{hackathon_id}/submissions/{submission_id}/pdf")
async def export_submission_pdf(
    hackathon_id: str,
    submission_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    from app.services.pdf_generator import AcademicPdfGenerator

    hk = await _get_hackathon_or_404(db, hackathon_id)
    res = await db.execute(
        select(ProjectSubmission).where(ProjectSubmission.id == submission_id, ProjectSubmission.hackathon_id == hk.id)
    )
    sub = res.scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=404, detail="Submission not found.")

    serialized = await _serialize_submission(db, hk, sub, current_user)
    ev_res = await db.execute(
        select(ReviewerEvaluation).where(
            ReviewerEvaluation.submission_id == sub.id,
            ReviewerEvaluation.status == "FINALIZED",
        )
    )
    reviews = [
        {"weighted_score": e.weighted_score, "comments": e.comments}
        for e in ev_res.scalars().all()
    ]
    pdf_bytes = AcademicPdfGenerator().generate_hackathon_report_pdf(
        hackathon_name=hk.name,
        rubric_version=hk.rubric_version,
        submission_name=sub.project_name,
        team_name=serialized["team_name"],
        github_url=sub.github_url,
        commit_sha=sub.latest_commit_sha,
        scores=serialized["scores"],
        reviews=reviews,
    )
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in sub.project_name)[:40]
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="reposcope_hackathon_{safe_name}.pdf"'},
    )
