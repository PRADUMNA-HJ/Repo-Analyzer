"""Dependency & Security Intelligence (SCA) API endpoints."""
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth.access import verify_evaluation_access
from app.auth.dependencies import get_optional_current_user
from app.core.config import settings
from app.db.session import get_db
from app.dependencies_analyzer.dependency_service import DependencyIntelligenceService
from app.models.evaluation import Evaluation
from app.models.part2 import DependencySnapshot, DependencyVulnerability, RepositoryDependency
from app.models.user import User
from app.utils.rate_limiter import SlidingWindowRateLimiter, get_client_rate_key

router = APIRouter(tags=["Dependency & Security Intelligence"])
_scan_limiter = SlidingWindowRateLimiter(max_requests=settings.SCAN_RATE_LIMIT_PER_MINUTE, window_seconds=60)


async def _get_latest_snapshot(
    db: AsyncSession,
    analysis_id: str,
    current_user: Optional[User],
) -> DependencySnapshot:
    ev = await db.get(Evaluation, analysis_id)
    if not ev:
        raise HTTPException(status_code=404, detail=f"Analysis '{analysis_id}' not found.")
    await verify_evaluation_access(db, ev, current_user)

    res = await db.execute(
        select(DependencySnapshot)
        .where(DependencySnapshot.analysis_id == analysis_id)
        .options(
            selectinload(DependencySnapshot.dependencies)
            .selectinload(RepositoryDependency.vulnerabilities)
            .selectinload(DependencyVulnerability.advisory),
            selectinload(DependencySnapshot.vulnerabilities).selectinload(DependencyVulnerability.advisory),
        )
        .order_by(desc(DependencySnapshot.created_at))
        .limit(1)
    )
    snap = res.scalar_one_or_none()
    if not snap:
        raise HTTPException(
            status_code=404,
            detail="No dependency scan exists yet for this analysis. Trigger POST /dependencies/scan first.",
        )
    return snap


def _serialize_dep(d: RepositoryDependency) -> Dict[str, Any]:
    return {
        "id": d.id,
        "package_name": d.package_name,
        "ecosystem": d.ecosystem,
        "declared_version": d.declared_version,
        "resolved_version": d.resolved_version,
        "version_range": d.version_range,
        "is_direct": d.is_direct,
        "source_manifest": d.source_manifest,
        "lockfile_source": d.lockfile_source,
        "purl": d.purl,
        "license_spdx": d.license_spdx,
        "license_name": d.license_name,
        "license_source": d.license_source,
        "license_risk": d.license_risk,
        "latest_version": d.latest_version,
        "update_type": d.update_type,
        "extraction_confidence": d.extraction_confidence,
        "last_checked_at": d.last_checked_at.isoformat() if d.last_checked_at else None,
        "vulnerabilities": [
            {
                "id": v.id,
                "advisory_id": v.advisory_id,
                "cve_id": v.advisory.cve_id if v.advisory else None,
                "ghsa_id": v.advisory.ghsa_id if v.advisory else None,
                "severity": v.severity,
                "cvss_score": v.advisory.cvss_score if v.advisory else None,
                "summary": v.advisory.summary if v.advisory else "",
                "fixed_version": v.fixed_version,
                "match_status": v.match_status,
                "reachability_note": v.reachability_note,
                "source": v.advisory.source if v.advisory else "OSV.dev",
                "references": v.advisory.references_json if v.advisory else [],
            }
            for v in (d.vulnerabilities or [])
        ],
    }


@router.post("/analyses/{analysis_id}/dependencies/scan", status_code=status.HTTP_201_CREATED)
async def scan_dependencies(
    analysis_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> Dict[str, Any]:
    key = get_client_rate_key(request.client.host if request.client else None, current_user.id if current_user else None)
    _scan_limiter.check(key, "dependency scan")

    ev = await db.get(Evaluation, analysis_id)
    if not ev:
        raise HTTPException(status_code=404, detail=f"Analysis '{analysis_id}' not found.")
    await verify_evaluation_access(db, ev, current_user)

    svc = DependencyIntelligenceService()
    snap = await svc.scan_evaluation_dependencies(db, analysis_id)
    full_snap = await _get_latest_snapshot(db, analysis_id, current_user)
    return {
        "snapshot_id": full_snap.id,
        "analysis_id": full_snap.analysis_id,
        "repository_name": full_snap.repository_name,
        "scan_status": full_snap.scan_status,
        "error_message": full_snap.error_message,
        "manifests_detected": full_snap.manifests_detected,
        "lockfiles_detected": full_snap.lockfiles_detected,
        "total_count": full_snap.total_count,
        "direct_count": full_snap.direct_count,
        "transitive_count": full_snap.transitive_count,
        "outdated_count": full_snap.outdated_count,
        "unknown_version_count": full_snap.unknown_version_count,
        "vuln_counts": full_snap.vuln_counts_json,
        "license_summary": full_snap.license_summary_json,
        "last_checked_at": full_snap.last_checked_at.isoformat(),
    }


@router.get("/analyses/{analysis_id}/dependencies")
async def get_dependencies_summary(
    analysis_id: str,
    ecosystem: Optional[str] = Query(None),
    severity: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> Dict[str, Any]:
    snap = await _get_latest_snapshot(db, analysis_id, current_user)
    deps = list(snap.dependencies or [])
    if ecosystem:
        deps = [d for d in deps if d.ecosystem.lower() == ecosystem.lower().strip()]
    if q:
        term = q.lower().strip()
        deps = [d for d in deps if term in d.package_name.lower()]
    if severity:
        sev = severity.upper().strip()
        deps = [d for d in deps if any(v.severity == sev for v in (d.vulnerabilities or []))]

    return {
        "snapshot_id": snap.id,
        "analysis_id": snap.analysis_id,
        "repository_name": snap.repository_name,
        "scan_status": snap.scan_status,
        "error_message": snap.error_message,
        "manifests_detected": snap.manifests_detected,
        "lockfiles_detected": snap.lockfiles_detected,
        "total_count": snap.total_count,
        "direct_count": snap.direct_count,
        "transitive_count": snap.transitive_count,
        "outdated_count": snap.outdated_count,
        "unknown_version_count": snap.unknown_version_count,
        "vuln_counts": snap.vuln_counts_json,
        "license_summary": snap.license_summary_json,
        "last_checked_at": snap.last_checked_at.isoformat(),
        "items": [_serialize_dep(d) for d in deps],
    }


@router.get("/analyses/{analysis_id}/dependencies/graph")
async def get_dependency_graph(
    analysis_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> Dict[str, Any]:
    snap = await _get_latest_snapshot(db, analysis_id, current_user)
    return DependencyIntelligenceService.build_dependency_graph(snap)


@router.get("/analyses/{analysis_id}/dependencies/vulnerabilities")
async def get_dependency_vulnerabilities(
    analysis_id: str,
    severity: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> Dict[str, Any]:
    snap = await _get_latest_snapshot(db, analysis_id, current_user)
    items = []
    dep_map = {d.id: d for d in (snap.dependencies or [])}
    for v in (snap.vulnerabilities or []):
        if severity and v.severity != severity.upper():
            continue
        dep = dep_map.get(v.dependency_id)
        items.append({
            "id": v.id,
            "dependency_id": v.dependency_id,
            "package_name": dep.package_name if dep else "unknown",
            "ecosystem": dep.ecosystem if dep else "unknown",
            "resolved_version": dep.resolved_version if dep else None,
            "advisory_id": v.advisory_id,
            "cve_id": v.advisory.cve_id if v.advisory else None,
            "ghsa_id": v.advisory.ghsa_id if v.advisory else None,
            "severity": v.severity,
            "cvss_score": v.advisory.cvss_score if v.advisory else None,
            "summary": v.advisory.summary if v.advisory else "",
            "fixed_version": v.fixed_version,
            "match_status": v.match_status,
            "reachability_note": v.reachability_note,
            "source": v.advisory.source if v.advisory else "OSV.dev",
            "references": v.advisory.references_json if v.advisory else [],
        })
    return {
        "scan_status": snap.scan_status,
        "error_message": snap.error_message,
        "vuln_counts": snap.vuln_counts_json,
        "last_checked_at": snap.last_checked_at.isoformat(),
        "items": items,
    }


@router.get("/analyses/{analysis_id}/dependencies/licenses")
async def get_dependency_licenses(
    analysis_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> Dict[str, Any]:
    snap = await _get_latest_snapshot(db, analysis_id, current_user)
    return {
        "summary": snap.license_summary_json,
        "items": [
            {
                "id": d.id,
                "package_name": d.package_name,
                "ecosystem": d.ecosystem,
                "resolved_version": d.resolved_version,
                "license_spdx": d.license_spdx,
                "license_risk": d.license_risk,
                "license_source": d.license_source,
            }
            for d in (snap.dependencies or [])
        ],
    }


@router.get("/analyses/{analysis_id}/dependencies/{dependency_id}")
async def get_single_dependency(
    analysis_id: str,
    dependency_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> Dict[str, Any]:
    snap = await _get_latest_snapshot(db, analysis_id, current_user)
    dep = next((d for d in (snap.dependencies or []) if d.id == dependency_id), None)
    if not dep:
        raise HTTPException(status_code=404, detail="Dependency not found.")
    return _serialize_dep(dep)
