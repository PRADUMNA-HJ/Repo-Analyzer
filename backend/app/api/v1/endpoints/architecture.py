"""Interactive software architecture graph API endpoints."""
from collections import defaultdict
from typing import Dict, List, Optional, Set
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth.access import verify_evaluation_access
from app.auth.dependencies import get_optional_current_user
from app.db.session import get_db
from app.models.evaluation import Evaluation
from app.models.intelligence import AnalysisFinding, ArchitectureSnapshot
from app.models.user import User
from app.schemas.intelligence import (
    AnalysisFindingResponse,
    ArchitectureEdgeSchema,
    ArchitectureGraphResponse,
    ArchitectureNodeDetailResponse,
    ArchitectureNodeSchema,
)
from app.utils.safe_github_url import build_safe_github_source_url

router = APIRouter(tags=["Architecture Visualizer"])

_LAYER_NODE_TYPES: Dict[str, Set[str]] = {
    "structure": {"PROJECT", "DIRECTORY", "FILE"},
    "dependencies": {"FILE", "EXTERNAL_PACKAGE"},
    "api_flow": {"FILE", "API_ROUTE", "DATABASE_MODEL", "CLASS"},
    "symbols": {"FILE", "CLASS", "DATABASE_MODEL", "FUNCTION"},
}
_LAYER_EDGE_TYPES: Dict[str, Set[str]] = {
    "structure": {"CONTAINS"},
    "dependencies": {"IMPORTS", "USES"},
    "api_flow": {"EXPOSES_ROUTE", "MAPS_TO_MODEL", "IMPORTS", "DEFINES"},
    "symbols": {"DEFINES", "INHERITS", "CALLS"},
}


async def _load_eval_and_snapshot(
    db: AsyncSession,
    analysis_id: str,
    repository: Optional[str],
    current_user: Optional[User],
):
    ev_res = await db.execute(
        select(Evaluation)
        .where(Evaluation.id == analysis_id)
        .options(
            selectinload(Evaluation.projects),
            selectinload(Evaluation.architecture_snapshots),
        )
    )
    evaluation = ev_res.scalar_one_or_none()
    if not evaluation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Analysis '{analysis_id}' not found.")

    await verify_evaluation_access(db, evaluation, current_user)

    snapshots = evaluation.architecture_snapshots or []
    available_repos = [s.repository_name for s in snapshots]
    if not snapshots:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No architecture graph snapshot is available for analysis '{analysis_id}'.",
        )

    chosen = snapshots[0]
    if repository:
        match = next((s for s in snapshots if s.repository_name.lower() == repository.lower().strip()), None)
        if not match:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Architecture snapshot for repository '{repository}' not found.",
            )
        chosen = match

    repo_url_map = {p.name.lower(): p.repo_url for p in (evaluation.projects or [])}
    repo_url = repo_url_map.get(chosen.repository_name.lower()) or (
        next(iter(repo_url_map.values()), None)
    )
    return evaluation, chosen, available_repos, repo_url


def _enrich_nodes(
    raw_nodes: List[dict],
    finding_counts: Dict[str, int],
    repo_url: Optional[str],
    ref: Optional[str],
) -> List[ArchitectureNodeSchema]:
    enriched: List[ArchitectureNodeSchema] = []
    for n in raw_nodes:
        fp = n.get("file_path")
        s_line = n.get("start_line")
        e_line = n.get("end_line")
        source_url = (
            build_safe_github_source_url(repo_url, ref, fp, s_line, e_line)
            if fp and n.get("type") not in ("DIRECTORY", "PROJECT", "EXTERNAL_PACKAGE")
            else None
        )
        enriched.append(ArchitectureNodeSchema(
            id=n["id"],
            type=n["type"],
            label=n["label"],
            file_path=fp,
            language=n.get("language"),
            start_line=s_line,
            end_line=e_line,
            metadata=n.get("metadata") or {},
            source_url=source_url,
            finding_count=finding_counts.get((fp or "").lower(), 0) if n.get("type") == "FILE" else 0,
        ))
    return enriched


@router.get("/analyses/{analysis_id}/architecture", response_model=ArchitectureGraphResponse)
async def get_architecture_graph(
    analysis_id: str,
    repository: Optional[str] = Query(None, description="Repository name if multi-project profile analysis"),
    layer: str = Query("full", description="full | structure | dependencies | api_flow | symbols"),
    node_types: Optional[str] = Query(None, description="Comma-separated node types filter"),
    limit: int = Query(250, ge=10, le=500),
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> ArchitectureGraphResponse:
    """Return persisted interactive architecture graph nodes and edges."""
    evaluation, snap, available_repos, repo_url = await _load_eval_and_snapshot(
        db, analysis_id, repository, current_user
    )

    f_res = await db.execute(
        select(AnalysisFinding.file_path).where(
            AnalysisFinding.analysis_id == analysis_id,
            AnalysisFinding.file_path.is_not(None),
        )
    )
    finding_counts: Dict[str, int] = defaultdict(int)
    for (fp,) in f_res.all():
        if fp:
            finding_counts[fp.lower()] += 1

    raw_nodes = list(snap.nodes_json or [])
    raw_edges = list(snap.edges_json or [])

    layer_key = layer.lower().strip()
    if layer_key in _LAYER_NODE_TYPES:
        allowed_nt = _LAYER_NODE_TYPES[layer_key]
        allowed_et = _LAYER_EDGE_TYPES[layer_key]
        raw_edges = [e for e in raw_edges if e.get("type") in allowed_et]
        raw_nodes = [n for n in raw_nodes if n.get("type") in allowed_nt]
        if layer_key in ("api_flow", "dependencies"):
            connected_ids = {e["source"] for e in raw_edges} | {e["target"] for e in raw_edges}
            if layer_key == "api_flow":
                # Keep all routes/models plus connected files
                raw_nodes = [
                    n for n in raw_nodes
                    if n.get("type") in ("API_ROUTE", "DATABASE_MODEL") or n["id"] in connected_ids
                ]
            elif connected_ids:
                raw_nodes = [n for n in raw_nodes if n["id"] in connected_ids]

    if node_types:
        custom_types = {t.strip().upper() for t in node_types.split(",") if t.strip()}
        raw_nodes = [n for n in raw_nodes if n.get("type") in custom_types]

    raw_nodes = raw_nodes[:limit]
    kept_ids = {n["id"] for n in raw_nodes}
    raw_edges = [e for e in raw_edges if e["source"] in kept_ids and e["target"] in kept_ids]

    ref = snap.commit_sha or snap.default_branch or "main"
    nodes = _enrich_nodes(raw_nodes, finding_counts, repo_url, ref)
    edges = [ArchitectureEdgeSchema(**e) for e in raw_edges]

    stats = dict(snap.stats_json or {})
    stats["visible_nodes"] = len(nodes)
    stats["visible_edges"] = len(edges)

    return ArchitectureGraphResponse(
        analysis_id=analysis_id,
        repository_name=snap.repository_name,
        default_branch=snap.default_branch,
        commit_sha=snap.commit_sha,
        analyzer_version=snap.analyzer_version,
        layer=layer_key,
        nodes=nodes,
        edges=edges,
        stats=stats,
        available_repositories=available_repos,
    )


@router.get("/analyses/{analysis_id}/architecture/search", response_model=List[ArchitectureNodeSchema])
async def search_architecture_nodes(
    analysis_id: str,
    q: str = Query(..., min_length=1, max_length=100, description="Search query on node label or path"),
    repository: Optional[str] = Query(None),
    limit: int = Query(30, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> List[ArchitectureNodeSchema]:
    """Search architecture graph nodes by label, path, or type."""
    _, snap, _, repo_url = await _load_eval_and_snapshot(db, analysis_id, repository, current_user)
    term = q.lower().strip()
    matches = [
        n for n in (snap.nodes_json or [])
        if term in n.get("label", "").lower()
        or term in (n.get("file_path") or "").lower()
        or term in n.get("type", "").lower()
    ][:limit]
    ref = snap.commit_sha or snap.default_branch or "main"
    return _enrich_nodes(matches, {}, repo_url, ref)


@router.get("/analyses/{analysis_id}/architecture/nodes/{node_id:path}", response_model=ArchitectureNodeDetailResponse)
async def get_architecture_node_detail(
    analysis_id: str,
    node_id: str,
    repository: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> ArchitectureNodeDetailResponse:
    """Return detailed metadata, imports, dependents, and findings for one architecture node."""
    _, snap, _, repo_url = await _load_eval_and_snapshot(db, analysis_id, repository, current_user)
    raw_nodes = snap.nodes_json or []
    raw_edges = snap.edges_json or []

    node_map = {n["id"]: n for n in raw_nodes}
    target = node_map.get(node_id)
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Node '{node_id}' not found.")

    imports_ids: List[str] = []
    dependents_ids: List[str] = []
    related_ids: List[str] = []
    incident_edges: List[ArchitectureEdgeSchema] = []

    for e in raw_edges:
        if e["source"] == node_id:
            incident_edges.append(ArchitectureEdgeSchema(**e))
            if e["type"] in ("IMPORTS", "USES", "MAPS_TO_MODEL"):
                imports_ids.append(e["target"])
            else:
                related_ids.append(e["target"])
        elif e["target"] == node_id:
            incident_edges.append(ArchitectureEdgeSchema(**e))
            if e["type"] in ("IMPORTS", "USES", "MAPS_TO_MODEL"):
                dependents_ids.append(e["source"])
            else:
                related_ids.append(e["source"])

    ref = snap.commit_sha or snap.default_branch or "main"

    # Fetch associated findings for this node's file path
    associated_findings: List[AnalysisFindingResponse] = []
    fp = target.get("file_path")
    if fp:
        f_res = await db.execute(
            select(AnalysisFinding).where(
                AnalysisFinding.analysis_id == analysis_id,
                AnalysisFinding.file_path == fp,
            )
        )
        for f in f_res.scalars().all():
            associated_findings.append(AnalysisFindingResponse(
                id=f.id,
                analysis_id=f.analysis_id,
                project_id=f.project_id,
                repository_name=f.repository_name,
                rule_id=f.rule_id,
                title=f.title,
                description=f.description,
                category=f.category,
                pillar=f.pillar,
                severity=f.severity,
                confidence=f.confidence,
                file_path=f.file_path,
                start_line=f.start_line,
                end_line=f.end_line,
                symbol_name=f.symbol_name,
                evidence_summary=f.evidence_summary,
                redacted_excerpt=f.redacted_excerpt,
                recommendation=f.recommendation,
                remediation_guidance=f.remediation_guidance,
                status=f.status,
                fingerprint=f.fingerprint,
                metadata_json=f.metadata_json,
                source_url=build_safe_github_source_url(repo_url, ref, f.file_path, f.start_line, f.end_line),
                created_at=f.created_at.isoformat() if f.created_at else "",
            ))

    return ArchitectureNodeDetailResponse(
        analysis_id=analysis_id,
        repository_name=snap.repository_name,
        node=_enrich_nodes([target], {fp.lower(): len(associated_findings)} if fp else {}, repo_url, ref)[0],
        imports=_enrich_nodes([node_map[i] for i in dict.fromkeys(imports_ids) if i in node_map], {}, repo_url, ref),
        dependents=_enrich_nodes([node_map[i] for i in dict.fromkeys(dependents_ids) if i in node_map], {}, repo_url, ref),
        related_nodes=_enrich_nodes([node_map[i] for i in dict.fromkeys(related_ids) if i in node_map][:25], {}, repo_url, ref),
        edges=incident_edges[:60],
        findings=associated_findings,
    )
