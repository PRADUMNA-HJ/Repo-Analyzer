import uuid
import logging
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.analysis.findings.registry import default_registry
from app.core.config import settings
from app.models.evaluation import Evaluation
from app.models.intelligence import AnalysisFinding, ArchitectureSnapshot, FindingRuleMetadata
from app.models.project import EvaluatedProject
from app.models.audit import AuditRecord
from app.schemas.analysis import AnalysisResponse, DetailedProjectAnalysis, AnalysisStage

logger = logging.getLogger("reposcope.persistence")


class EvaluationPersistenceService:
    """Handles persisting AnalysisResponse objects to PostgreSQL/SQLite via SQLAlchemy 2.0."""

    @staticmethod
    async def persist_evaluation(
        db: AsyncSession,
        response: AnalysisResponse,
        user_id: Optional[str] = None,
        ip_address: Optional[str] = None
    ) -> Evaluation:
        """Persists a complete AnalysisResponse into relational tables."""
        # Calculate overall score: average of analyzed projects or top project's score
        overall_score = 0.0
        if response.analyzed_projects:
            overall_score = round(response.analyzed_projects[0].overall_score, 1)

        eval_date = datetime.now(timezone.utc)
        if response.evaluation_date:
            try:
                eval_date = datetime.fromisoformat(response.evaluation_date.replace("Z", "+00:00"))
            except Exception:
                pass

        user_profile_data = response.user_profile.model_dump() if response.user_profile else None
        excluded_data = [ex.model_dump() for ex in response.excluded_repositories] if response.excluded_repositories else []

        eval_id = response.analysis_id or str(uuid.uuid4())

        # Check if evaluation already exists (e.g. from background task re-save)
        existing = await db.execute(select(Evaluation).where(Evaluation.id == eval_id))
        eval_record = existing.scalar_one_or_none()

        if not eval_record:
            eval_record = Evaluation(
                id=eval_id,
                target_type=response.target_type.value if hasattr(response.target_type, "value") else str(response.target_type),
                target_identifier=response.target_identifier,
                is_demo=response.is_demo,
                methodology_version=response.rubric_version or settings.METHODOLOGY_VERSION,
                total_repositories_found=response.total_repositories_found,
                overall_score=overall_score,
                disclaimer=response.disclaimer,
                user_profile=user_profile_data,
                excluded_repositories=excluded_data,
                branch=response.branch or (response.analyzed_projects[0].default_branch if response.analyzed_projects else None),
                commit_sha=response.commit_sha or (response.analyzed_projects[0].commit_sha if response.analyzed_projects else None),
                analyzer_version=response.analyzer_version or settings.ANALYZER_VERSION,
                rubric_version=response.rubric_version or settings.RUBRIC_VERSION,
                ruleset_version=response.ruleset_version or settings.RULESET_VERSION,
                architecture_summary=response.architecture_summary,
                job_status="COMPLETED",
                job_stage="COMPLETED",
                job_progress=100,
                created_by_user_id=user_id,
                evaluation_date=eval_date,
            )
            db.add(eval_record)
            await db.flush()

        # Upsert rule catalog metadata cleanly once per persist if empty
        existing_rules_res = await db.execute(select(FindingRuleMetadata.rule_id))
        existing_rule_ids = {r[0] for r in existing_rules_res.all()}
        for meta in default_registry.export_metadata(settings.RULESET_VERSION):
            if meta["rule_id"] not in existing_rule_ids:
                db.add(FindingRuleMetadata(**meta, is_active=1))

        # Track existing findings & arch snapshots for idempotent re-saves
        existing_fp_res = await db.execute(
            select(AnalysisFinding.fingerprint).where(AnalysisFinding.analysis_id == eval_record.id)
        )
        existing_fps = {r[0] for r in existing_fp_res.all()}

        existing_arch_res = await db.execute(
            select(ArchitectureSnapshot.repository_name).where(ArchitectureSnapshot.analysis_id == eval_record.id)
        )
        existing_arch_repos = {r[0] for r in existing_arch_res.all()}

        # Add Evaluated Projects + Findings + Architecture Snapshots
        for p in response.analyzed_projects:
            # Check if project already stored
            proj_id = f"{eval_id}_{p.id}"
            existing_proj = await db.execute(select(EvaluatedProject).where(EvaluatedProject.id == proj_id))
            if not existing_proj.scalar_one_or_none():
                tech_stack_data = [ts.model_dump() for ts in p.tech_stack] if p.tech_stack else []
                lang_data = [lb.model_dump() for lb in p.language_breakdown] if p.language_breakdown else []
                crit_data = [cb.model_dump() for cb in p.criteria_breakdown] if p.criteria_breakdown else []
                sec_data = [sf.model_dump() for sf in p.security_findings] if p.security_findings else []
                ev_data = [ef.model_dump() for ef in p.evidence_files] if p.evidence_files else []
                comp_data = p.complexity_metrics.model_dump() if p.complexity_metrics else None

                project_record = EvaluatedProject(
                    id=proj_id,
                    evaluation_id=eval_record.id,
                    name=p.name,
                    display_name=p.display_name,
                    description=p.description,
                    repo_url=p.repo_url,
                    overall_score=p.overall_score,
                    rank=p.rank,
                    summary=p.summary,
                    stars=p.stars,
                    forks=p.forks,
                    primary_language=p.primary_language,
                    problem_solved=p.problem_solved,
                    architecture_notes=p.architecture_notes,
                    confidence_score=p.confidence_score,
                    confidence_label=p.confidence_label,
                    key_features=p.key_features,
                    tech_stack=tech_stack_data,
                    language_breakdown=lang_data,
                    criteria_breakdown=crit_data,
                    strengths=p.strengths,
                    weaknesses=p.weaknesses,
                    recommendations=p.recommendations,
                    complexity_metrics=comp_data,
                    security_findings=sec_data,
                    evidence_files=ev_data,
                )
                db.add(project_record)

            # Persist structured findings
            for sf in (p.structured_findings or []):
                fp = sf.get("fingerprint") or ""
                if not fp or fp in existing_fps:
                    continue
                existing_fps.add(fp)
                db.add(AnalysisFinding(
                    id=str(uuid.uuid4()),
                    analysis_id=eval_record.id,
                    project_id=proj_id,
                    repository_name=sf.get("repository_name") or p.name,
                    rule_id=sf.get("rule_id", "UNKNOWN"),
                    title=sf.get("title", "Engineering Finding"),
                    description=sf.get("description", ""),
                    category=sf.get("category", "general"),
                    pillar=sf.get("pillar", "code-quality"),
                    severity=str(sf.get("severity", "INFO")).upper(),
                    confidence=str(sf.get("confidence", "MEDIUM")).upper(),
                    file_path=sf.get("file_path"),
                    start_line=sf.get("start_line"),
                    end_line=sf.get("end_line"),
                    symbol_name=sf.get("symbol_name"),
                    evidence_summary=sf.get("evidence_summary", ""),
                    redacted_excerpt=sf.get("redacted_excerpt"),
                    recommendation=sf.get("recommendation", ""),
                    remediation_guidance=sf.get("remediation_guidance", ""),
                    status=str(sf.get("status", "OPEN")).upper(),
                    fingerprint=fp,
                    metadata_json=sf.get("metadata") or sf.get("metadata_json") or {},
                ))

            # Persist immutable architecture graph snapshot
            if p.architecture_graph and p.name not in existing_arch_repos:
                existing_arch_repos.add(p.name)
                db.add(ArchitectureSnapshot(
                    id=str(uuid.uuid4()),
                    analysis_id=eval_record.id,
                    project_id=proj_id,
                    repository_name=p.name,
                    default_branch=p.default_branch or "main",
                    commit_sha=p.commit_sha or eval_record.commit_sha,
                    analyzer_version=eval_record.analyzer_version,
                    nodes_json=p.architecture_graph.get("nodes", []),
                    edges_json=p.architecture_graph.get("edges", []),
                    stats_json=p.architecture_graph.get("stats", {}),
                ))

        # Audit Record
        audit = AuditRecord(
            evaluation_id=eval_record.id,
            user_id=user_id,
            action="EVALUATION_PERSISTED",
            details={
                "target_identifier": eval_record.target_identifier,
                "overall_score": overall_score,
                "project_count": len(response.analyzed_projects),
                "is_demo": response.is_demo,
            },
            ip_address=ip_address,
        )
        db.add(audit)
        await db.commit()
        await db.refresh(eval_record)
        logger.info(f"Successfully persisted evaluation '{eval_record.id}' for target '{eval_record.target_identifier}'")
        return eval_record

    @staticmethod
    def evaluation_to_analysis_response(evaluation: Evaluation) -> AnalysisResponse:
        """Reconstructs an AnalysisResponse schema from an Evaluation database entity."""
        analyzed_projects: List[DetailedProjectAnalysis] = []
        for p in (evaluation.projects or []):
            proj_short_id = p.id.split("_", 1)[-1] if "_" in p.id else p.id
            analyzed_projects.append(
                DetailedProjectAnalysis(
                    id=proj_short_id,
                    name=p.name,
                    display_name=p.display_name,
                    description=p.description,
                    repo_url=p.repo_url,
                    overall_score=p.overall_score,
                    rank=p.rank,
                    summary=p.summary,
                    stars=p.stars,
                    forks=p.forks,
                    primary_language=p.primary_language,
                    problem_solved=p.problem_solved,
                    architecture_notes=p.architecture_notes,
                    confidence_score=p.confidence_score,
                    confidence_label=p.confidence_label,
                    key_features=p.key_features or [],
                    tech_stack=p.tech_stack or [],
                    language_breakdown=p.language_breakdown or [],
                    criteria_breakdown=p.criteria_breakdown or [],
                    strengths=p.strengths or [],
                    weaknesses=p.weaknesses or [],
                    recommendations=p.recommendations or [],
                    complexity_metrics=p.complexity_metrics,
                    security_findings=p.security_findings or [],
                    evidence_files=p.evidence_files or [],
                )
            )

        eval_date_str = ""
        if evaluation.evaluation_date:
            eval_date_str = evaluation.evaluation_date.isoformat()

        return AnalysisResponse(
            is_demo=evaluation.is_demo,
            target_type=evaluation.target_type,
            target_identifier=evaluation.target_identifier,
            total_repositories_found=evaluation.total_repositories_found,
            analyzed_projects=analyzed_projects,
            evaluation_date=eval_date_str,
            disclaimer=evaluation.disclaimer or "",
            analysis_id=evaluation.id,
            status=AnalysisStage.COMPLETED,
            user_profile=evaluation.user_profile,
            excluded_repositories=evaluation.excluded_repositories or [],
            branch=evaluation.branch,
            commit_sha=evaluation.commit_sha,
            analyzer_version=evaluation.analyzer_version or settings.ANALYZER_VERSION,
            rubric_version=evaluation.rubric_version or evaluation.methodology_version or settings.RUBRIC_VERSION,
            ruleset_version=evaluation.ruleset_version or settings.RULESET_VERSION,
            architecture_summary=evaluation.architecture_summary,
        )

