"""Reusable analysis ownership and authorization guard."""
from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.evaluation import Evaluation
from app.models.user import User

PRIVILEGED_ROLES = {"FACULTY", "ADMIN", "REVIEWER"}


async def verify_evaluation_access(
    db: AsyncSession,
    evaluation: Evaluation,
    current_user: Optional[User],
) -> None:
    """Enforce access rules on an Evaluation snapshot.

    - FACULTY, ADMIN, and REVIEWER roles can view all evaluations.
    - Public/anonymous/demo evaluations (created_by_user_id is None) are viewable.
    - Student-owned evaluations cannot be viewed by other STUDENT accounts or unauthenticated callers.
    """
    if current_user and current_user.role in PRIVILEGED_ROLES:
        return
    if evaluation.created_by_user_id is None or evaluation.is_demo:
        return
    if current_user and current_user.id == evaluation.created_by_user_id:
        return

    # Check whether the owner is a STUDENT (private academic submission)
    owner_res = await db.execute(select(User.role).where(User.id == evaluation.created_by_user_id))
    owner_role = owner_res.scalar_one_or_none()
    if owner_role == "STUDENT":
        if not current_user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication is required to view this student evaluation.",
            )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. You do not have permission to view another student's evaluation.",
        )
