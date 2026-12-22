"""Domain logic for the Hackathon Evaluation Workspace (Part 3)."""
from datetime import datetime, timezone
from statistics import median
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.evaluation import Evaluation
from app.models.part3 import (
    EvaluationAuditLog,
    Hackathon,
    ProjectSubmission,
    ReviewerAssignment,
    ReviewerEvaluation,
)

HACKATHON_STATUSES = {
    "DRAFT",
    "UPCOMING",
    "REGISTRATION_OPEN",
    "SUBMISSION_OPEN",
    "SUBMISSION_CLOSED",
    "EVALUATION_IN_PROGRESS",
    "EVALUATION_COMPLETED",
    "RESULTS_PUBLISHED",
    "ARCHIVED",
}

DEFAULT_JUDGING_RUBRIC: List[Dict[str, Any]] = [
    {
        "criterion_id": "innovation",
        "name": "Innovation & Originality",
        "description": "Uniqueness of the idea and creative approach to the problem.",
        "max_score": 10,
        "weight": 20.0,
        "guidance": "Score 9-10 for genuinely novel approaches; 5-7 for solid incremental improvements.",
        "required": True,
        "sort_order": 1,
    },
    {
        "criterion_id": "problem_relevance",
        "name": "Problem Relevance",
        "description": "Alignment with the hackathon theme and clarity of the problem statement.",
        "max_score": 10,
        "weight": 15.0,
        "guidance": "Assess whether the project directly addresses a concrete user need.",
        "required": True,
        "sort_order": 2,
    },
    {
        "criterion_id": "technical_implementation",
        "name": "Technical Implementation",
        "description": "Depth of engineering, architecture, and working prototype quality.",
        "max_score": 10,
        "weight": 20.0,
        "guidance": "Cross-reference with the separate automated RepoScope technical assessment.",
        "required": True,
        "sort_order": 3,
    },
    {
        "criterion_id": "real_world_impact",
        "name": "Real-World Impact",
        "description": "Potential usefulness and measurable benefit to target users.",
        "max_score": 10,
        "weight": 15.0,
        "guidance": "Consider adoption friction and practical value.",
        "required": True,
        "sort_order": 4,
    },
    {
        "criterion_id": "user_experience",
        "name": "User Experience",
        "description": "Usability, accessibility, responsiveness, and visual polish.",
        "max_score": 10,
        "weight": 10.0,
        "guidance": "Evaluate workflow clarity and error handling.",
        "required": True,
        "sort_order": 5,
    },
    {
        "criterion_id": "scalability_feasibility",
        "name": "Scalability & Feasibility",
        "description": "Deployment readiness, maintainability, and cost/reliability feasibility.",
        "max_score": 10,
        "weight": 10.0,
        "guidance": "Consider security, modularity, and realistic growth path.",
        "required": True,
        "sort_order": 6,
    },
    {
        "criterion_id": "presentation_quality",
        "name": "Presentation Quality",
        "description": "Clarity of documentation, demo video, slides, and pitch.",
        "max_score": 10,
        "weight": 10.0,
        "guidance": "Reward clear evidence and concise technical storytelling.",
        "required": True,
        "sort_order": 7,
    },
]


def ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    """Normalize naive or offset-aware datetimes to timezone-aware UTC."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def validate_hackathon_dates(
    start_date: datetime,
    end_date: datetime,
    submission_deadline: datetime,
    submission_start: Optional[datetime] = None,
    evaluation_start: Optional[datetime] = None,
    evaluation_deadline: Optional[datetime] = None,
    publication_date: Optional[datetime] = None,
) -> None:
    """Validate chronological consistency of hackathon dates."""
    s = ensure_utc(start_date)
    e = ensure_utc(end_date)
    sub_d = ensure_utc(submission_deadline)
    sub_s = ensure_utc(submission_start)
    ev_s = ensure_utc(evaluation_start)
    ev_d = ensure_utc(evaluation_deadline)
    pub = ensure_utc(publication_date)

    if e < s:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="end_date cannot precede start_date.",
        )
    if sub_s and sub_d < sub_s:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="submission_deadline cannot precede submission_start.",
        )
    if sub_d < s or sub_d > e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="submission_deadline must fall within [start_date, end_date].",
        )
    if ev_s and ev_s < (sub_s or s):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="evaluation_start cannot precede submission_start or start_date.",
        )
    if ev_s and ev_d and ev_d < ev_s:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="evaluation_deadline cannot precede evaluation_start.",
        )
    if pub and ev_s and pub < ev_s:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="publication_date cannot precede evaluation_start.",
        )


def validate_rubric(rubric: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Validate judging rubric structure and verify weights sum to 100%."""
    if not rubric:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Judging rubric must contain at least one criterion.",
        )
    seen_ids = set()
    total_weight = 0.0
    normalized: List[Dict[str, Any]] = []
    for idx, item in enumerate(rubric, start=1):
        cid = str(item.get("criterion_id", "")).strip()
        name = str(item.get("name", "")).strip()
        if not cid or not name:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Each rubric criterion must have a non-empty criterion_id and name.",
            )
        if cid in seen_ids:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Duplicate rubric criterion_id '{cid}'.",
            )
        seen_ids.add(cid)
        max_score = float(item.get("max_score", 10))
        weight = float(item.get("weight", 0))
        if max_score <= 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Criterion '{cid}' max_score must be greater than 0.",
            )
        if weight < 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Criterion '{cid}' weight cannot be negative.",
            )
        total_weight += weight
        normalized.append(
            {
                "criterion_id": cid,
                "name": name,
                "description": str(item.get("description", "")).strip(),
                "max_score": max_score,
                "weight": round(weight, 4),
                "guidance": str(item.get("guidance", "")).strip(),
                "required": bool(item.get("required", True)),
                "sort_order": int(item.get("sort_order", idx)),
            }
        )
    if abs(total_weight - 100.0) > 0.01:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Rubric criterion weights must sum to 100.0% (got {total_weight:.2f}%).",
        )
    return sorted(normalized, key=lambda c: c["sort_order"])


def validate_safe_http_url(url: Optional[str], field_name: str, require_github: bool = False) -> Optional[str]:
    """Ensure user-provided URLs use safe http/https schemes and optionally github.com."""
    if url is None or not str(url).strip():
        if require_github:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"{field_name} is required.",
            )
        return None
    cleaned = str(url).strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"{field_name} must be a valid http:// or https:// URL.",
        )
    if require_github:
        host = parsed.netloc.lower()
        if host not in {"github.com", "www.github.com"}:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"{field_name} must point to a GitHub repository (github.com).",
            )
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) < 2:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"{field_name} must include both owner and repository name.",
            )
    return cleaned


def compute_weighted_human_score(
    rubric: List[Dict[str, Any]],
    criterion_scores: Dict[str, float],
    is_finalizing: bool = False,
) -> float:
    """Calculate normalized weighted score out of 10.0 from rubric criterion scores."""
    weighted_sum = 0.0
    for c in rubric:
        cid = c["criterion_id"]
        max_score = float(c.get("max_score", 10))
        weight = float(c.get("weight", 0))
        required = bool(c.get("required", True))

        if cid not in criterion_scores or criterion_scores[cid] is None:
            if is_finalizing and required:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Required rubric criterion '{c['name']}' ({cid}) is missing.",
                )
            continue

        raw_val = float(criterion_scores[cid])
        if raw_val < 0 or raw_val > max_score:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Score for '{c['name']}' ({cid}) must be between 0 and {max_score}.",
            )
        normalized_10 = (raw_val / max_score) * 10.0
        weighted_sum += normalized_10 * (weight / 100.0)
    return round(weighted_sum, 3)


def aggregate_submission_scores(
    hackathon: Hackathon,
    submission: ProjectSubmission,
    assignments: List[ReviewerAssignment],
    evaluations: List[ReviewerEvaluation],
    technical_score: Optional[float],
    aggregation_method: str = "average",
) -> Dict[str, Any]:
    """Aggregate finalized human judge evaluations while keeping machine scores separate."""
    finalized = [e for e in evaluations if e.status == "FINALIZED"]
    assigned_count = len(assignments)
    completed_count = len(finalized)
    is_provisional = completed_count == 0 or (assigned_count > 0 and completed_count < assigned_count)

    human_scores = [float(e.weighted_score) for e in finalized]
    human_score: Optional[float] = None
    criterion_averages: Dict[str, float] = {}

    if human_scores:
        if aggregation_method == "median":
            human_score = round(float(median(human_scores)), 3)
        else:
            human_score = round(sum(human_scores) / len(human_scores), 3)

        for c in (hackathon.rubric_json or []):
            cid = c["criterion_id"]
            vals = [
                float(e.criterion_scores_json[cid])
                for e in finalized
                if cid in (e.criterion_scores_json or {})
            ]
            if vals:
                criterion_averages[cid] = round(sum(vals) / len(vals), 3)

    # Optional explicitly configured composite score — NEVER hides separate scores
    composite_score: Optional[float] = None
    composite_cfg = hackathon.composite_config_json
    if composite_cfg and composite_cfg.get("enabled") and human_score is not None and technical_score is not None:
        hw = float(composite_cfg.get("human_weight", 0.7))
        tw = float(composite_cfg.get("technical_weight", 0.3))
        denom = hw + tw
        if denom > 0:
            composite_score = round(((human_score * hw) + (technical_score * tw)) / denom, 3)

    return {
        "human_score": human_score,
        "technical_score": round(float(technical_score), 3) if technical_score is not None else None,
        "composite_score": composite_score,
        "composite_enabled": bool(composite_cfg and composite_cfg.get("enabled")),
        "criterion_averages": criterion_averages,
        "assigned_reviewers": assigned_count,
        "finalized_reviews": completed_count,
        "draft_reviews": len([e for e in evaluations if e.status == "DRAFT"]),
        "aggregation_method": aggregation_method,
        "is_provisional": is_provisional,
        "status_label": "PROVISIONAL" if is_provisional else "COMPLETE",
    }


def assign_competition_ranks(rows: List[Dict[str, Any]], sort_key: str = "ranking_score") -> List[Dict[str, Any]]:
    """Standard competition ranking (1, 1, 3...) with explicit tie indicator."""
    sorted_rows = sorted(
        rows,
        key=lambda r: (
            r.get(sort_key) is not None,
            r.get(sort_key) if r.get(sort_key) is not None else -1.0,
            r.get("technical_score") if r.get("technical_score") is not None else -1.0,
        ),
        reverse=True,
    )
    prev_score: Optional[float] = None
    prev_rank = 0
    for idx, row in enumerate(sorted_rows, start=1):
        val = row.get(sort_key)
        if val is not None and prev_score is not None and abs(val - prev_score) < 1e-6:
            row["rank"] = prev_rank
            row["is_tied"] = True
            sorted_rows[idx - 2]["is_tied"] = True
        else:
            row["rank"] = idx
            row["is_tied"] = False
            prev_rank = idx
            prev_score = val
    return sorted_rows


async def record_hackathon_audit(
    db: AsyncSession,
    hackathon_id: str,
    entity_type: str,
    entity_id: str,
    actor_user_id: Optional[str],
    action: str,
    details: Optional[Dict[str, Any]] = None,
) -> None:
    """Append an immutable audit log entry for hackathon actions."""
    log = EvaluationAuditLog(
        hackathon_id=hackathon_id,
        entity_type=entity_type,
        entity_id=entity_id,
        actor_user_id=actor_user_id,
        action=action,
        details_json=details or {},
    )
    db.add(log)


async def fetch_technical_score(db: AsyncSession, analysis_id: Optional[str]) -> Tuple[Optional[float], Optional[str]]:
    """Fetch persisted RepoScope overall score and rubric version from an Evaluation."""
    if not analysis_id:
        return None, None
    res = await db.execute(
        select(Evaluation.overall_score, Evaluation.rubric_version).where(Evaluation.id == analysis_id)
    )
    row = res.first()
    if not row:
        return None, None
    return float(row[0]), row[1]
