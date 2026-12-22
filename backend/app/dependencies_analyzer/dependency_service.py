"""Dependency & Security Intelligence (SCA) orchestration service."""
from datetime import datetime, timezone
import os
from typing import Any, Dict, List, Optional, Set
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.dependencies_analyzer.license_service import classify_license, summarize_licenses
from app.dependencies_analyzer.models import ParsedDependency
from app.dependencies_analyzer.osv_provider import OSVProvider
from app.dependencies_analyzer.parsers.npm_parser import (
    parse_package_json,
    parse_package_lock_json,
    parse_pnpm_lock,
    parse_yarn_lock,
)
from app.dependencies_analyzer.parsers.other_parsers import (
    parse_cargo_lock,
    parse_cargo_toml,
    parse_conanfile_txt,
    parse_go_mod,
    parse_gradle,
    parse_pom_xml,
    parse_vcpkg_json,
)
from app.dependencies_analyzer.parsers.python_parser import (
    parse_pipfile_lock,
    parse_poetry_lock,
    parse_pyproject_toml,
    parse_requirements_txt,
)
from app.models.evaluation import Evaluation
from app.models.part2 import (
    DependencyRelationship,
    DependencySnapshot,
    DependencyVulnerability,
    RepositoryDependency,
)
from app.services.github_client import GitHubClient

_SUPPORTED_MANIFEST_FILES = {
    "package.json",
    "requirements.txt",
    "pyproject.toml",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "go.mod",
    "cargo.toml",
    "conanfile.txt",
    "vcpkg.json",
}
_SUPPORTED_LOCKFILES = {
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "poetry.lock",
    "pipfile.lock",
    "cargo.lock",
    "go.sum",
}


class DependencyIntelligenceService:
    """Extracts dependencies statically, queries OSV.dev advisories, classifies licenses, and persists snapshots."""

    def __init__(self, osv_provider: Optional[OSVProvider] = None) -> None:
        self.osv_provider = osv_provider or OSVProvider()
        self.github_client = GitHubClient()

    def parse_files(self, files: Dict[str, str]) -> tuple[List[ParsedDependency], List[str], List[str]]:
        """Parse manifest & lockfile contents into deduplicated ParsedDependency records."""
        manifests_found: List[str] = []
        lockfiles_found: List[str] = []
        direct_deps: List[ParsedDependency] = []
        direct_npm_names: Set[str] = set()
        direct_py_names: Set[str] = set()
        direct_cargo_names: Set[str] = set()

        # Pass 1: manifests (establish direct dependencies)
        for path, content in files.items():
            base = os.path.basename(path).lower()
            if not content:
                continue
            if base == "package.json":
                manifests_found.append(path)
                parsed = parse_package_json(path, content)
                direct_deps.extend(parsed)
                direct_npm_names.update(d.package_name for d in parsed)
            elif base == "requirements.txt":
                manifests_found.append(path)
                parsed = parse_requirements_txt(path, content)
                direct_deps.extend(parsed)
                direct_py_names.update(d.package_name.lower() for d in parsed)
            elif base == "pyproject.toml":
                manifests_found.append(path)
                parsed = parse_pyproject_toml(path, content)
                direct_deps.extend(parsed)
                direct_py_names.update(d.package_name.lower() for d in parsed)
            elif base == "pom.xml":
                manifests_found.append(path)
                direct_deps.extend(parse_pom_xml(path, content))
            elif base in ("build.gradle", "build.gradle.kts"):
                manifests_found.append(path)
                direct_deps.extend(parse_gradle(path, content))
            elif base == "go.mod":
                manifests_found.append(path)
                direct_deps.extend(parse_go_mod(path, content))
            elif base == "cargo.toml":
                manifests_found.append(path)
                parsed = parse_cargo_toml(path, content)
                direct_deps.extend(parsed)
                direct_cargo_names.update(d.package_name.lower() for d in parsed)
            elif base == "conanfile.txt":
                manifests_found.append(path)
                direct_deps.extend(parse_conanfile_txt(path, content))
            elif base == "vcpkg.json":
                manifests_found.append(path)
                direct_deps.extend(parse_vcpkg_json(path, content))

        # Pass 2: lockfiles (exact resolved versions + transitive packages + licenses)
        lock_deps: List[ParsedDependency] = []
        for path, content in files.items():
            base = os.path.basename(path).lower()
            if not content:
                continue
            if base == "package-lock.json":
                lockfiles_found.append(path)
                lock_deps.extend(parse_package_lock_json(path, content, direct_npm_names))
            elif base == "pnpm-lock.yaml":
                lockfiles_found.append(path)
                lock_deps.extend(parse_pnpm_lock(path, content, direct_npm_names))
            elif base == "yarn.lock":
                lockfiles_found.append(path)
                lock_deps.extend(parse_yarn_lock(path, content, direct_npm_names))
            elif base == "poetry.lock":
                lockfiles_found.append(path)
                lock_deps.extend(parse_poetry_lock(path, content, direct_py_names))
            elif base == "pipfile.lock":
                lockfiles_found.append(path)
                lock_deps.extend(parse_pipfile_lock(path, content, direct_py_names))
            elif base == "cargo.lock":
                lockfiles_found.append(path)
                lock_deps.extend(parse_cargo_lock(path, content, direct_cargo_names))
            elif base == "go.sum":
                lockfiles_found.append(path)

        # Merge direct manifest metadata with resolved lockfile entries
        merged: Dict[tuple, ParsedDependency] = {}
        for d in direct_deps:
            key = (d.ecosystem, d.package_name.lower())
            merged[key] = d

        for ld in lock_deps:
            key = (ld.ecosystem, ld.package_name.lower())
            if key in merged:
                existing = merged[key]
                existing.resolved_version = existing.resolved_version or ld.resolved_version
                existing.lockfile_source = ld.lockfile_source
                existing.license_spdx = existing.license_spdx or ld.license_spdx
                existing.purl = ld.purl or existing.purl
                existing.extraction_confidence = "HIGH"
            else:
                merged[key] = ld

        return list(merged.values()), sorted(set(manifests_found)), sorted(set(lockfiles_found))

    async def scan_evaluation_dependencies(
        self,
        db: AsyncSession,
        analysis_id: str,
        provided_files: Optional[Dict[str, str]] = None,
    ) -> DependencySnapshot:
        """Scan dependencies for a persisted Evaluation snapshot and query OSV.dev."""
        ev_res = await db.execute(
            select(Evaluation).where(Evaluation.id == analysis_id).options(selectinload(Evaluation.projects))
        )
        ev = ev_res.scalar_one_or_none()
        if not ev:
            raise ValueError(f"Analysis '{analysis_id}' not found.")

        top_proj = sorted(ev.projects, key=lambda p: p.rank)[0] if ev.projects else None
        repo_name = top_proj.name if top_proj else ev.target_identifier
        files_to_parse: Dict[str, str] = provided_files or {}

        # Fetch manifest & lockfiles from GitHub when live repo and not directly supplied
        if not files_to_parse and not ev.is_demo and top_proj and "/" in ev.target_identifier:
            owner, rname = ev.target_identifier.split("/", 1)
            branch = ev.branch or top_proj.default_branch if hasattr(top_proj, "default_branch") else "main"
            try:
                tree = await self.github_client.get_repo_tree(owner, rname, branch)
                candidate_paths = [
                    item["path"] for item in tree
                    if item.get("type") == "blob"
                    and os.path.basename(item.get("path", "")).lower() in (_SUPPORTED_MANIFEST_FILES | _SUPPORTED_LOCKFILES)
                    and "node_modules" not in item.get("path", "")
                ][:15]
                for path in candidate_paths:
                    content = await self.github_client.get_raw_file_content(owner, rname, path, branch)
                    if content:
                        files_to_parse[path] = content
            except Exception:
                pass
        elif not files_to_parse and ev.is_demo:
            # Clearly labeled illustrative demo manifest (still queried cleanly / marked as demo)
            files_to_parse = {
                "backend/requirements.txt": "fastapi==0.115.0\nsqlalchemy==2.0.36\nhttpx==0.28.0\n",
                "frontend/package.json": '{"dependencies": {"react": "^18.3.1", "axios": "^1.7.9", "vite": "6.0.3"}}',
            }

        parsed_deps, manifests, lockfiles = self.parse_files(files_to_parse)
        now = datetime.now(timezone.utc)

        if not parsed_deps:
            snap = DependencySnapshot(
                analysis_id=analysis_id,
                repository_name=repo_name,
                scan_status="NO_MANIFESTS",
                manifests_detected=manifests,
                lockfiles_detected=lockfiles,
                total_count=0,
                vuln_counts_json={"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0, "UNKNOWN": 0},
                license_summary_json={"by_spdx": {}, "by_risk": {"PERMISSIVE": 0, "REVIEW_REQUIRED": 0, "UNKNOWN": 0}},
                last_checked_at=now,
            )
            db.add(snap)
            await db.commit()
            await db.refresh(snap)
            return snap

        # Query OSV.dev advisory API (cached in DB)
        osv_query_list = [
            {"ecosystem": d.ecosystem, "name": d.package_name, "version": d.resolved_version}
            for d in parsed_deps
        ]
        matches_by_idx, scan_status, error_msg = await self.osv_provider.lookup_batch(db, osv_query_list)

        vuln_counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0, "UNKNOWN": 0}
        direct_cnt = sum(1 for d in parsed_deps if d.is_direct)
        trans_cnt = len(parsed_deps) - direct_cnt
        unknown_ver_cnt = sum(1 for d in parsed_deps if not d.resolved_version)

        snap = DependencySnapshot(
            analysis_id=analysis_id,
            repository_name=repo_name,
            scan_status=scan_status,
            manifests_detected=manifests,
            lockfiles_detected=lockfiles,
            total_count=len(parsed_deps),
            direct_count=direct_cnt,
            transitive_count=trans_cnt,
            outdated_count=0,
            unknown_version_count=unknown_ver_cnt,
            vuln_counts_json={},
            license_summary_json={},
            error_message=error_msg,
            last_checked_at=now,
        )
        db.add(snap)
        await db.flush()

        dep_entities: List[RepositoryDependency] = []
        for idx, d in enumerate(parsed_deps):
            spdx, lic_name, lic_risk = classify_license(d.license_spdx)
            dep_obj = RepositoryDependency(
                snapshot_id=snap.id,
                package_name=d.package_name,
                ecosystem=d.ecosystem,
                declared_version=d.declared_version,
                resolved_version=d.resolved_version,
                version_range=d.version_range,
                is_direct=d.is_direct,
                source_manifest=d.source_manifest,
                lockfile_source=d.lockfile_source,
                purl=d.purl,
                license_spdx=spdx,
                license_name=lic_name,
                license_source="lockfile" if d.lockfile_source and spdx else None,
                license_risk=lic_risk,
                update_type="UNKNOWN",
                extraction_confidence=d.extraction_confidence,
                last_checked_at=now,
            )
            db.add(dep_obj)
            dep_entities.append(dep_obj)
        await db.flush()

        # Persist direct/transitive relationships and vulnerability links
        for idx, dep_obj in enumerate(dep_entities):
            db.add(DependencyRelationship(
                snapshot_id=snap.id,
                parent_dependency_id=None,
                child_dependency_id=dep_obj.id,
                relationship_type="DIRECT" if dep_obj.is_direct else "TRANSITIVE",
            ))
            for adv in matches_by_idx.get(idx, []):
                sev = adv.severity if adv.severity in vuln_counts else "UNKNOWN"
                vuln_counts[sev] = vuln_counts.get(sev, 0) + 1
                db.add(DependencyVulnerability(
                    snapshot_id=snap.id,
                    dependency_id=dep_obj.id,
                    advisory_id=adv.advisory_id,
                    match_status="AFFECTED_RESOLVED" if dep_obj.resolved_version else "UNKNOWN_VERSION",
                    severity=sev,
                    fixed_version=adv.fixed_version,
                    reachability_note="Matched statically by ecosystem & resolved version via OSV.dev. Runtime reachability is not verified.",
                ))

        snap.vuln_counts_json = dict(vuln_counts)
        snap.license_summary_json = summarize_licenses(dep_entities)
        await db.commit()
        await db.refresh(snap)
        return snap

    @staticmethod
    def build_dependency_graph(snap: DependencySnapshot) -> Dict[str, Any]:
        """Build React Flow compatible graph JSON highlighting vulnerable packages."""
        nodes = [
            {
                "id": f"app:{snap.repository_name}",
                "type": "PROJECT",
                "label": snap.repository_name,
                "metadata": {"total": snap.total_count, "scan_status": snap.scan_status},
            }
        ]
        edges = []
        app_id = f"app:{snap.repository_name}"

        for dep in (snap.dependencies or [])[:120]:
            vulns = dep.vulnerabilities or []
            severities = [v.severity for v in vulns]
            nodes.append({
                "id": f"dep:{dep.id}",
                "type": "DIRECT_DEP" if dep.is_direct else "TRANSITIVE_DEP",
                "label": f"{dep.package_name}@{dep.resolved_version or dep.declared_version or '?'}",
                "metadata": {
                    "dependency_id": dep.id,
                    "ecosystem": dep.ecosystem,
                    "is_direct": dep.is_direct,
                    "resolved_version": dep.resolved_version,
                    "license_spdx": dep.license_spdx,
                    "license_risk": dep.license_risk,
                    "vuln_count": len(vulns),
                    "highest_severity": (
                        "CRITICAL" if "CRITICAL" in severities else
                        "HIGH" if "HIGH" in severities else
                        "MEDIUM" if "MEDIUM" in severities else
                        "LOW" if "LOW" in severities else None
                    ),
                },
            })
            if dep.is_direct:
                edges.append({
                    "id": f"edge:{app_id}->{dep.id}",
                    "source": app_id,
                    "target": f"dep:{dep.id}",
                    "type": "DIRECT",
                })
        return {"nodes": nodes, "edges": edges, "scan_status": snap.scan_status}
