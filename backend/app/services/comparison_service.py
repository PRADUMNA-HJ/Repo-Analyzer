"""Version-aware analysis snapshot comparison service."""
from typing import Any, Dict, List, Optional, Set, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.evaluation import Evaluation
from app.models.intelligence import AnalysisFinding, ArchitectureSnapshot
from app.schemas.intelligence import (
    AnalysisComparisonResponse,
    ArchitectureDiffSchema,
    FindingDiffItemSchema,
    PillarDeltaSchema,
    SnapshotMetadataResponse,
)

_SEVERITY_RANK = {"INFO": 0, "LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}


def _build_snapshot_meta(ev: Evaluation, finding_count: int) -> SnapshotMetadataResponse:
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
        finding_count=finding_count,
        architecture_summary=ev.architecture_summary,
    )


def _extract_pillar_map(ev: Evaluation) -> Dict[str, Dict[str, Any]]:
    """Use the primary/rank-1 project's 8-pillar breakdown for comparison."""
    if not ev.projects:
        return {}
    top = sorted(ev.projects, key=lambda p: p.rank)[0]
    out: Dict[str, Dict[str, Any]] = {}
    for c in (top.criteria_breakdown or []):
        cid = c.get("id")
        if cid:
            out[cid] = {
                "name": c.get("name", cid),
                "weight": int(c.get("weight", 10)),
                "score": float(c.get("score", 0.0)),
            }
    return out


def _collect_arch_sets(snapshots: List[ArchitectureSnapshot]) -> Tuple[Set[str], Set[str], Set[Tuple[str, str, str]], Set[str]]:
    files: Set[str] = set()
    symbols: Set[str] = set()
    deps: Set[Tuple[str, str, str]] = set()
    unparseable: Set[str] = set()

    for snap in snapshots:
        for node in (snap.nodes_json or []):
            ntype = node.get("type")
            fp = node.get("file_path")
            if ntype == "FILE" and fp:
                files.add(fp)
                meta = node.get("metadata") or {}
                if meta.get("parse_error"):
                    unparseable.add(fp)
            elif ntype in ("CLASS", "DATABASE_MODEL", "API_ROUTE", "FUNCTION"):
                symbols.add(f"{ntype}:{node.get('label')} ({fp or ''})")

        for edge in (snap.edges_json or []):
            if edge.get("type") in ("IMPORTS", "USES", "MAPS_TO_MODEL"):
                deps.add((edge.get("source", ""), edge.get("type", ""), edge.get("target", "")))

    return files, symbols, deps, unparseable


def _diff_item(
    f: AnalysisFinding,
    change_type: str,
    prev_sev: Optional[str] = None,
    latest_sev: Optional[str] = None,
) -> FindingDiffItemSchema:
    return FindingDiffItemSchema(
        fingerprint=f.fingerprint,
        change_type=change_type,
        rule_id=f.rule_id,
        title=f.title,
        pillar=f.pillar,
        category=f.category,
        file_path=f.file_path,
        start_line=f.start_line,
        previous_severity=prev_sev,
        latest_severity=latest_sev,
        confidence=f.confidence,
        evidence_summary=f.evidence_summary,
        finding_id=f.id,
        analysis_id=f.analysis_id,
    )


class ComparisonService:
    """Computes structured diffs across two persisted Evaluation snapshots."""

    @staticmethod
    async def compare(
        db: AsyncSession,
        from_id: str,
        to_id: str,
    ) -> Tuple[Optional[AnalysisComparisonResponse], Optional[str]]:
        stmt = (
            select(Evaluation)
            .where(Evaluation.id.in_([from_id, to_id]))
            .options(
                selectinload(Evaluation.projects),
                selectinload(Evaluation.findings),
                selectinload(Evaluation.architecture_snapshots),
            )
        )
        res = await db.execute(stmt)
        found = {ev.id: ev for ev in res.scalars().all()}
        ev_from = found.get(from_id)
        ev_to = found.get(to_id)

        if not ev_from or not ev_to:
            missing = from_id if not ev_from else to_id
            return None, f"Snapshot '{missing}' not found."

        warnings: List[str] = []
        same_repo = ev_from.target_identifier.lower() == ev_to.target_identifier.lower()
        if not same_repo:
            warnings.append(
                f"Snapshots belong to different targets ('{ev_from.target_identifier}' vs '{ev_to.target_identifier}'). Findings and file diffs may not correspond directly."
            )

        from_rubric = ev_from.rubric_version or ev_from.methodology_version or "2.1.0"
        to_rubric = ev_to.rubric_version or ev_to.methodology_version or "2.1.0"
        from_analyzer = ev_from.analyzer_version or "3.1.0"
        to_analyzer = ev_to.analyzer_version or "3.1.0"
        from_ruleset = ev_from.ruleset_version or "1.0.0"
        to_ruleset = ev_to.ruleset_version or "1.0.0"

        score_compatible = True
        if from_rubric != to_rubric:
            score_compatible = False
            warnings.append(
                f"Rubric version mismatch (v{from_rubric} vs v{to_rubric}). Raw score deltas are suppressed to avoid misleading comparisons."
            )
        if from_analyzer != to_analyzer:
            warnings.append(
                f"Analyzer version changed (v{from_analyzer} vs v{to_analyzer}). New static checks may explain finding count differences."
            )
        if from_ruleset != to_ruleset:
            warnings.append(
                f"Ruleset version changed (v{from_ruleset} vs v{to_ruleset}). Finding diffs should be reviewed alongside rule changes."
            )

        # Score deltas
        overall_delta: Optional[float] = None
        overall_trend = "UNAVAILABLE"
        if score_compatible:
            overall_delta = round(ev_to.overall_score - ev_from.overall_score, 2)
            if overall_delta > 0:
                overall_trend = "IMPROVED"
            elif overall_delta < 0:
                overall_trend = "REGRESSED"
            else:
                overall_trend = "UNCHANGED"

        from_pillars = _extract_pillar_map(ev_from)
        to_pillars = _extract_pillar_map(ev_to)
        all_pillar_ids = list(dict.fromkeys(list(from_pillars.keys()) + list(to_pillars.keys())))

        pillar_deltas: List[PillarDeltaSchema] = []
        for pid in all_pillar_ids:
            p_prev = from_pillars.get(pid)
            p_next = to_pillars.get(pid)
            prev_score = p_prev["score"] if p_prev else None
            next_score = p_next["score"] if p_next else None
            name = (p_next or p_prev or {}).get("name", pid)
            weight = (p_next or p_prev or {}).get("weight", 10)
            delta = None
            trend = "UNAVAILABLE"
            if score_compatible and prev_score is not None and next_score is not None:
                delta = round(next_score - prev_score, 2)
                if delta > 0:
                    trend = "IMPROVED"
                elif delta < 0:
                    trend = "REGRESSED"
                else:
                    trend = "UNCHANGED"
            pillar_deltas.append(PillarDeltaSchema(
                pillar_id=pid,
                name=name,
                weight=weight,
                previous_score=prev_score,
                latest_score=next_score,
                delta=delta,
                trend=trend,
            ))

        # Architecture diff + unparseable file tracking (never falsely mark unparseable findings resolved!)
        from_files, from_syms, from_deps, _ = _collect_arch_sets(ev_from.architecture_snapshots or [])
        to_files, to_syms, to_deps, to_unparseable = _collect_arch_sets(ev_to.architecture_snapshots or [])

        added_files = sorted(to_files - from_files)
        removed_files = sorted(from_files - to_files)
        added_syms = sorted(to_syms - from_syms)[:80]
        removed_syms = sorted(from_syms - to_syms)[:80]
        added_deps = [
            {"source": s, "type": t, "target": d}
            for s, t, d in sorted(to_deps - from_deps)[:80]
        ]
        removed_deps = [
            {"source": s, "type": t, "target": d}
            for s, t, d in sorted(from_deps - to_deps)[:80]
        ]

        arch_diff = ArchitectureDiffSchema(
            added_files=added_files[:100],
            removed_files=removed_files[:100],
            added_symbols=added_syms,
            removed_symbols=removed_syms,
            added_dependencies=added_deps,
            removed_dependencies=removed_deps,
            summary={
                "added_files": len(added_files),
                "removed_files": len(removed_files),
                "added_symbols": len(to_syms - from_syms),
                "removed_symbols": len(from_syms - to_syms),
                "added_dependencies": len(to_deps - from_deps),
                "removed_dependencies": len(from_deps - to_deps),
            },
        )

        # Finding diff by stable fingerprint
        from_map = {f.fingerprint: f for f in (ev_from.findings or [])}
        to_map = {f.fingerprint: f for f in (ev_to.findings or [])}

        new_findings: List[FindingDiffItemSchema] = []
        resolved_findings: List[FindingDiffItemSchema] = []
        persistent_findings: List[FindingDiffItemSchema] = []
        severity_changed: List[FindingDiffItemSchema] = []
        unverifiable: List[FindingDiffItemSchema] = []

        for fp, f_to in to_map.items():
            if fp not in from_map:
                new_findings.append(_diff_item(f_to, "NEW", latest_sev=f_to.severity))
            else:
                f_from = from_map[fp]
                if f_from.severity != f_to.severity:
                    severity_changed.append(_diff_item(f_to, "SEVERITY_CHANGED", prev_sev=f_from.severity, latest_sev=f_to.severity))
                else:
                    persistent_findings.append(_diff_item(f_to, "PERSISTENT", prev_sev=f_from.severity, latest_sev=f_to.severity))

        for fp, f_from in from_map.items():
            if fp not in to_map:
                # Never falsely mark resolved if the file failed to parse in the latest snapshot!
                if f_from.file_path and f_from.file_path in to_unparseable:
                    unverifiable.append(_diff_item(f_from, "UNVERIFIABLE", prev_sev=f_from.severity))
                else:
                    resolved_findings.append(_diff_item(f_from, "RESOLVED", prev_sev=f_from.severity))

        findings_summary = {
            "previous_total": len(from_map),
            "latest_total": len(to_map),
            "new": len(new_findings),
            "resolved": len(resolved_findings),
            "persistent": len(persistent_findings),
            "severity_changed": len(severity_changed),
            "unverifiable": len(unverifiable),
        }

        metadata_changes = {
            "commit_sha": {"from": ev_from.commit_sha, "to": ev_to.commit_sha},
            "branch": {"from": ev_from.branch, "to": ev_to.branch},
            "analyzer_version": {"from": from_analyzer, "to": to_analyzer},
            "rubric_version": {"from": from_rubric, "to": to_rubric},
            "ruleset_version": {"from": from_ruleset, "to": to_ruleset},
        }

        return AnalysisComparisonResponse(
            from_snapshot=_build_snapshot_meta(ev_from, len(from_map)),
            to_snapshot=_build_snapshot_meta(ev_to, len(to_map)),
            same_repository=same_repo,
            score_comparison_compatible=score_compatible,
            compatibility_warnings=warnings,
            overall_score_previous=ev_from.overall_score,
            overall_score_latest=ev_to.overall_score,
            overall_score_delta=overall_delta,
            overall_trend=overall_trend,
            pillar_deltas=pillar_deltas,
            findings_summary=findings_summary,
            new_findings=sorted(new_findings, key=lambda x: -_SEVERITY_RANK.get(x.latest_severity or "INFO", 0)),
            resolved_findings=sorted(resolved_findings, key=lambda x: -_SEVERITY_RANK.get(x.previous_severity or "INFO", 0)),
            persistent_findings=sorted(persistent_findings, key=lambda x: -_SEVERITY_RANK.get(x.latest_severity or "INFO", 0)),
            severity_changed_findings=severity_changed,
            unverifiable_findings=unverifiable,
            architecture_diff=arch_diff,
            metadata_changes=metadata_changes,
        ), None
