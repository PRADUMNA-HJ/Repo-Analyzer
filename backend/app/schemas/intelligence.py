"""Pydantic schemas for findings, architecture graphs, snapshots, and comparisons."""
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class FindingRuleSchema(BaseModel):
    rule_id: str
    title: str
    description: str
    category: str
    pillar: str
    default_severity: str
    default_confidence: str
    ruleset_version: str


class AnalysisFindingResponse(BaseModel):
    id: str
    analysis_id: str
    project_id: Optional[str] = None
    repository_name: Optional[str] = None
    rule_id: str
    title: str
    description: str
    category: str
    pillar: str
    severity: str
    confidence: str
    file_path: Optional[str] = None
    start_line: Optional[int] = None
    end_line: Optional[int] = None
    symbol_name: Optional[str] = None
    evidence_summary: str
    redacted_excerpt: Optional[str] = None
    recommendation: str
    remediation_guidance: str
    status: str
    fingerprint: str
    metadata_json: Optional[Dict[str, Any]] = None
    source_url: Optional[str] = None
    created_at: str


class FindingStatusUpdateRequest(BaseModel):
    status: str = Field(..., description="One of: OPEN, ACKNOWLEDGED, RESOLVED, ACCEPTED_RISK")


class FindingsSummaryResponse(BaseModel):
    total: int
    by_severity: Dict[str, int]
    by_pillar: Dict[str, int]
    by_status: Dict[str, int] = Field(default_factory=dict)


class FindingsListResponse(BaseModel):
    analysis_id: str
    items: List[AnalysisFindingResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
    summary: FindingsSummaryResponse
    ruleset_version: Optional[str] = None


class ArchitectureNodeSchema(BaseModel):
    id: str
    type: str
    label: str
    file_path: Optional[str] = None
    language: Optional[str] = None
    start_line: Optional[int] = None
    end_line: Optional[int] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    source_url: Optional[str] = None
    finding_count: int = 0


class ArchitectureEdgeSchema(BaseModel):
    id: str
    source: str
    target: str
    type: str
    confidence: str
    relationship_origin: str
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ArchitectureGraphResponse(BaseModel):
    analysis_id: str
    repository_name: str
    default_branch: str
    commit_sha: Optional[str] = None
    analyzer_version: str
    layer: str = "full"
    nodes: List[ArchitectureNodeSchema]
    edges: List[ArchitectureEdgeSchema]
    stats: Dict[str, Any]
    available_repositories: List[str] = Field(default_factory=list)


class ArchitectureNodeDetailResponse(BaseModel):
    analysis_id: str
    repository_name: str
    node: ArchitectureNodeSchema
    imports: List[ArchitectureNodeSchema] = Field(default_factory=list)
    dependents: List[ArchitectureNodeSchema] = Field(default_factory=list)
    related_nodes: List[ArchitectureNodeSchema] = Field(default_factory=list)
    edges: List[ArchitectureEdgeSchema] = Field(default_factory=list)
    findings: List[AnalysisFindingResponse] = Field(default_factory=list)


class SnapshotMetadataResponse(BaseModel):
    analysis_id: str
    target_type: str
    target_identifier: str
    is_demo: bool
    branch: Optional[str] = None
    commit_sha: Optional[str] = None
    analyzer_version: str
    rubric_version: str
    ruleset_version: str
    overall_score: float
    total_repositories_found: int
    evaluation_date: str
    job_status: str
    finding_count: int = 0
    architecture_summary: Optional[Dict[str, Any]] = None


class PillarDeltaSchema(BaseModel):
    pillar_id: str
    name: str
    weight: int
    previous_score: Optional[float] = None
    latest_score: Optional[float] = None
    delta: Optional[float] = None
    trend: str  # IMPROVED, REGRESSED, UNCHANGED, UNAVAILABLE


class FindingDiffItemSchema(BaseModel):
    fingerprint: str
    change_type: str  # NEW, RESOLVED, PERSISTENT, SEVERITY_CHANGED, UNVERIFIABLE
    rule_id: str
    title: str
    pillar: str
    category: str
    file_path: Optional[str] = None
    start_line: Optional[int] = None
    previous_severity: Optional[str] = None
    latest_severity: Optional[str] = None
    confidence: str
    evidence_summary: str
    finding_id: Optional[str] = None
    analysis_id: Optional[str] = None


class ArchitectureDiffSchema(BaseModel):
    added_files: List[str] = Field(default_factory=list)
    removed_files: List[str] = Field(default_factory=list)
    added_symbols: List[str] = Field(default_factory=list)
    removed_symbols: List[str] = Field(default_factory=list)
    added_dependencies: List[Dict[str, str]] = Field(default_factory=list)
    removed_dependencies: List[Dict[str, str]] = Field(default_factory=list)
    summary: Dict[str, int] = Field(default_factory=dict)


class AnalysisComparisonResponse(BaseModel):
    from_snapshot: SnapshotMetadataResponse
    to_snapshot: SnapshotMetadataResponse
    same_repository: bool
    score_comparison_compatible: bool
    compatibility_warnings: List[str] = Field(default_factory=list)
    overall_score_previous: float
    overall_score_latest: float
    overall_score_delta: Optional[float] = None
    overall_trend: str
    pillar_deltas: List[PillarDeltaSchema]
    findings_summary: Dict[str, int]
    new_findings: List[FindingDiffItemSchema]
    resolved_findings: List[FindingDiffItemSchema]
    persistent_findings: List[FindingDiffItemSchema]
    severity_changed_findings: List[FindingDiffItemSchema]
    unverifiable_findings: List[FindingDiffItemSchema]
    architecture_diff: ArchitectureDiffSchema
    metadata_changes: Dict[str, Dict[str, Optional[str]]]
