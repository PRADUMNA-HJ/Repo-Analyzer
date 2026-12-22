"""Verifies improvement tasks against a subsequent analysis snapshot using stable fingerprints."""
from typing import Any, Dict, List, Set, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.evaluation import Evaluation
from app.models.intelligence import AnalysisFinding, ArchitectureSnapshot
from app.models.part2 import ImprovementTask, TaskActivity, TaskVerification


class TaskVerificationService:
    """Checks task completion objectively against a newer persisted Evaluation snapshot."""

    @staticmethod
    async def verify_task(
        db: AsyncSession,
        task_id: str,
        target_analysis_id: str,
        actor_user_id: str | None = None,
    ) -> Tuple[TaskVerification | None, str | None]:
        task_res = await db.execute(
            select(ImprovementTask)
            .where(ImprovementTask.id == task_id)
            .options(selectinload(ImprovementTask.finding_links))
        )
        task = task_res.scalar_one_or_none()
        if not task:
            return None, "Improvement task not found."

        target_res = await db.execute(
            select(Evaluation)
            .where(Evaluation.id == target_analysis_id)
            .options(
                selectinload(Evaluation.findings),
                selectinload(Evaluation.architecture_snapshots),
            )
        )
        target_eval = target_res.scalar_one_or_none()
        if not target_eval:
            return None, f"Target analysis snapshot '{target_analysis_id}' not found."

        if target_eval.id == task.analysis_id:
            return None, "Cannot verify a task against the exact same analysis snapshot that created it. Run a newer analysis first."

        linked_links = task.finding_links or []
        if not linked_links:
            verification = TaskVerification(
                task_id=task.id,
                verified_against_analysis_id=target_analysis_id,
                outcome="MANUAL_REVIEW_REQUIRED",
                details={"reason": "Custom task has no linked finding fingerprints; manual verification required."},
            )
            db.add(verification)
            await db.commit()
            await db.refresh(verification)
            return verification, None

        # Collect target fingerprints and detect unparseable files (never falsely verify if unparseable!)
        target_fps: Set[str] = {f.fingerprint for f in (target_eval.findings or [])}
        unparseable_files: Set[str] = set()
        for snap in (target_eval.architecture_snapshots or []):
            for node in (snap.nodes_json or []):
                if node.get("type") == "FILE" and (node.get("metadata") or {}).get("parse_error"):
                    if node.get("file_path"):
                        unparseable_files.add(node["file_path"])

        still_present: List[str] = []
        unverifiable: List[str] = []
        resolved: List[str] = []

        for link in linked_links:
            fp = link.finding_fingerprint
            if fp in target_fps:
                still_present.append(fp)
            elif link.file_path and link.file_path in unparseable_files:
                unverifiable.append(fp)
            else:
                resolved.append(fp)

        if still_present:
            outcome = "STILL_OPEN"
            if task.status == "COMPLETED":
                task.status = "REOPENED"
        elif unverifiable:
            outcome = "MANUAL_REVIEW_REQUIRED"
        else:
            outcome = "VERIFIED"
            task.status = "VERIFIED"

        details: Dict[str, Any] = {
            "total_linked_findings": len(linked_links),
            "resolved_count": len(resolved),
            "still_present_count": len(still_present),
            "unverifiable_count": len(unverifiable),
            "still_present_fingerprints": still_present,
            "unverifiable_fingerprints": unverifiable,
            "verified_commit_sha": target_eval.commit_sha,
        }

        verification = TaskVerification(
            task_id=task.id,
            verified_against_analysis_id=target_analysis_id,
            outcome=outcome,
            details=details,
        )
        db.add(verification)
        db.add(TaskActivity(
            task_id=task.id,
            user_id=actor_user_id,
            action="TASK_VERIFICATION_RUN",
            details={"outcome": outcome, "against_analysis_id": target_analysis_id, **details},
        ))
        await db.commit()
        await db.refresh(verification)
        return verification, None
