"""Orchestration service for creating, updating, and tracking improvement plans."""
from typing import Any, Dict, List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.improvement_planner.task_generator import generate_task_specs
from app.models.evaluation import Evaluation
from app.models.intelligence import AnalysisFinding
from app.models.part2 import (
    ImprovementPlan,
    ImprovementTask,
    TaskActivity,
    TaskFinding,
)

VALID_TASK_STATUSES = {"TODO", "IN_PROGRESS", "BLOCKED", "COMPLETED", "VERIFIED", "REOPENED", "WONT_FIX"}
VALID_PRIORITIES = {"CRITICAL", "HIGH", "MEDIUM", "LOW"}


class ImprovementPlannerService:
    """Deterministic service creating and persisting actionable improvement plans."""

    @staticmethod
    async def create_plan(
        db: AsyncSession,
        analysis_id: str,
        strategy: str = "FULL",
        title: Optional[str] = None,
        selected_finding_ids: Optional[List[str]] = None,
        created_by_user_id: Optional[str] = None,
    ) -> ImprovementPlan:
        ev_res = await db.execute(
            select(Evaluation)
            .where(Evaluation.id == analysis_id)
            .options(selectinload(Evaluation.findings), selectinload(Evaluation.projects))
        )
        ev = ev_res.scalar_one_or_none()
        if not ev:
            raise ValueError(f"Analysis '{analysis_id}' not found.")

        repo_name = ev.projects[0].name if ev.projects else ev.target_identifier
        strat = (strategy or "FULL").upper()
        plan = ImprovementPlan(
            analysis_id=analysis_id,
            repository_name=repo_name,
            title=title or f"{strat.replace('_', ' ').title()} Improvement Plan — {repo_name}",
            strategy=strat,
            description=f"Generated deterministically from analysis snapshot {analysis_id[:8]} using strategy '{strat}'.",
            created_by_user_id=created_by_user_id,
        )
        db.add(plan)
        await db.flush()

        specs = generate_task_specs(
            findings=list(ev.findings or []),
            strategy=strat,
            selected_finding_ids=selected_finding_ids,
        )

        for idx, spec in enumerate(specs):
            task = ImprovementTask(
                plan_id=plan.id,
                analysis_id=analysis_id,
                repository_name=repo_name,
                title=spec["title"],
                description=spec["description"],
                problem_explanation=spec["problem_explanation"],
                proposed_solution=spec["proposed_solution"],
                affected_files=spec["affected_files"],
                source_references=spec["source_references"],
                priority=spec["priority"],
                priority_score=spec["priority_score"],
                priority_reasoning=spec["priority_reasoning"],
                complexity=spec["complexity"],
                category=spec["category"],
                prerequisites=spec["prerequisites"],
                steps=spec["steps"],
                acceptance_criteria=spec["acceptance_criteria"],
                verification_instructions=spec["verification_instructions"],
                status="TODO",
                position=idx,
            )
            db.add(task)
            await db.flush()

            for f in spec["findings"]:
                db.add(TaskFinding(
                    task_id=task.id,
                    finding_id=f.id,
                    finding_fingerprint=f.fingerprint,
                    rule_id=f.rule_id,
                    file_path=f.file_path,
                    severity=f.severity,
                ))

            db.add(TaskActivity(
                task_id=task.id,
                user_id=created_by_user_id,
                action="TASK_GENERATED",
                details={"strategy": strat, "linked_findings": len(spec["findings"]), "priority_score": spec["priority_score"]},
            ))

        await db.commit()
        refreshed = await db.execute(
            select(ImprovementPlan)
            .where(ImprovementPlan.id == plan.id)
            .options(
                selectinload(ImprovementPlan.tasks).selectinload(ImprovementTask.finding_links),
                selectinload(ImprovementPlan.tasks).selectinload(ImprovementTask.activities),
                selectinload(ImprovementPlan.tasks).selectinload(ImprovementTask.verifications),
            )
        )
        return refreshed.scalar_one()

    @staticmethod
    def compute_progress(plan: ImprovementPlan) -> Dict[str, Any]:
        tasks = plan.tasks or []
        by_status = {st: 0 for st in VALID_TASK_STATUSES}
        by_priority = {pr: 0 for pr in VALID_PRIORITIES}
        by_complexity: Dict[str, int] = {"SMALL": 0, "MEDIUM": 0, "LARGE": 0, "UNKNOWN": 0}
        for t in tasks:
            by_status[t.status] = by_status.get(t.status, 0) + 1
            by_priority[t.priority] = by_priority.get(t.priority, 0) + 1
            by_complexity[t.complexity] = by_complexity.get(t.complexity, 0) + 1

        total = len(tasks)
        done = by_status.get("COMPLETED", 0) + by_status.get("VERIFIED", 0)
        progress_pct = round((done / total) * 100.0, 1) if total else 0.0
        verified_pct = round((by_status.get("VERIFIED", 0) / total) * 100.0, 1) if total else 0.0
        return {
            "total_tasks": total,
            "by_status": by_status,
            "by_priority": by_priority,
            "by_complexity": by_complexity,
            "completion_percent": progress_pct,
            "verified_percent": verified_pct,
            "critical_and_high_count": by_priority.get("CRITICAL", 0) + by_priority.get("HIGH", 0),
        }
