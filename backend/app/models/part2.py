"""Part 2 SQLAlchemy ORM models: Improvement Planner, AI Mentor, and Dependency Intelligence."""
from datetime import datetime, timezone
import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _uuid() -> str:
    return str(uuid.uuid4())


# =====================================================================
# A. Intelligent Improvement Planner
# =====================================================================

class ImprovementPlan(Base):
    __tablename__ = "improvement_plans"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    analysis_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("evaluations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    repository_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    strategy: Mapped[str] = mapped_column(String(50), nullable=False, default="FULL")
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    tasks: Mapped[List["ImprovementTask"]] = relationship(
        "ImprovementTask",
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="ImprovementTask.position",
    )


class ImprovementTask(Base):
    __tablename__ = "improvement_tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    plan_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("improvement_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    analysis_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("evaluations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    repository_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    problem_explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    proposed_solution: Mapped[str] = mapped_column(Text, nullable=False, default="")
    affected_files: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    source_references: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="MEDIUM", index=True)
    priority_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, index=True)
    priority_reasoning: Mapped[str] = mapped_column(Text, nullable=False, default="")
    complexity: Mapped[str] = mapped_column(String(20), nullable=False, default="MEDIUM")
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="maintainability", index=True)
    prerequisites: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    steps: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    acceptance_criteria: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    verification_instructions: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="TODO", index=True)
    user_edited: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    user_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    due_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    assigned_user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    plan: Mapped["ImprovementPlan"] = relationship("ImprovementPlan", back_populates="tasks")
    finding_links: Mapped[List["TaskFinding"]] = relationship(
        "TaskFinding", back_populates="task", cascade="all, delete-orphan"
    )
    activities: Mapped[List["TaskActivity"]] = relationship(
        "TaskActivity", back_populates="task", cascade="all, delete-orphan", order_by="TaskActivity.created_at.desc()"
    )
    verifications: Mapped[List["TaskVerification"]] = relationship(
        "TaskVerification", back_populates="task", cascade="all, delete-orphan", order_by="TaskVerification.created_at.desc()"
    )

    __table_args__ = (
        Index("ix_tasks_plan_status", "plan_id", "status"),
        Index("ix_tasks_plan_priority", "plan_id", "priority"),
    )


class TaskFinding(Base):
    __tablename__ = "task_findings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("improvement_tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    finding_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("analysis_findings.id", ondelete="SET NULL"), nullable=True, index=True
    )
    finding_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    rule_id: Mapped[str] = mapped_column(String(100), nullable=False)
    file_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="MEDIUM")

    task: Mapped["ImprovementTask"] = relationship("ImprovementTask", back_populates="finding_links")


class TaskActivity(Base):
    __tablename__ = "task_activity"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("improvement_tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    details: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    task: Mapped["ImprovementTask"] = relationship("ImprovementTask", back_populates="activities")


class TaskVerification(Base):
    __tablename__ = "task_verifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("improvement_tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    verified_against_analysis_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("evaluations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    outcome: Mapped[str] = mapped_column(String(40), nullable=False)  # VERIFIED | STILL_OPEN | MANUAL_REVIEW_REQUIRED
    details: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    task: Mapped["ImprovementTask"] = relationship("ImprovementTask", back_populates="verifications")


# =====================================================================
# B. AI-Powered Repository Mentor
# =====================================================================

class MentorConversation(Base):
    __tablename__ = "mentor_conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    analysis_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("evaluations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    repository_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    commit_sha: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False, default="New Repository Chat")
    owner_user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    ai_provider: Mapped[str] = mapped_column(String(50), nullable=False, default="gemini")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    messages: Mapped[List["MentorMessage"]] = relationship(
        "MentorMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="MentorMessage.created_at",
    )


class MentorMessage(Base):
    __tablename__ = "mentor_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    conversation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mentor_conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user | assistant | system
    content: Mapped[str] = mapped_column(Text, nullable=False)
    citations_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    provider_used: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="COMPLETE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    conversation: Mapped["MentorConversation"] = relationship("MentorConversation", back_populates="messages")


# =====================================================================
# C. Dependency & Security Intelligence (SCA)
# =====================================================================

class DependencySnapshot(Base):
    __tablename__ = "dependency_snapshots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    analysis_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("evaluations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    repository_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    scan_status: Mapped[str] = mapped_column(String(32), nullable=False, default="COMPLETED", index=True)
    manifests_detected: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    lockfiles_detected: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    total_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    direct_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    transitive_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    outdated_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unknown_version_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    vuln_counts_json: Mapped[Dict[str, int]] = mapped_column(JSON, nullable=False, default=dict)
    license_summary_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    dependencies: Mapped[List["RepositoryDependency"]] = relationship(
        "RepositoryDependency", back_populates="snapshot", cascade="all, delete-orphan"
    )
    relationships: Mapped[List["DependencyRelationship"]] = relationship(
        "DependencyRelationship", back_populates="snapshot", cascade="all, delete-orphan"
    )
    vulnerabilities: Mapped[List["DependencyVulnerability"]] = relationship(
        "DependencyVulnerability", back_populates="snapshot", cascade="all, delete-orphan"
    )


class RepositoryDependency(Base):
    __tablename__ = "repository_dependencies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    snapshot_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("dependency_snapshots.id", ondelete="CASCADE"), nullable=False, index=True
    )
    package_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    ecosystem: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    declared_version: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    resolved_version: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    version_range: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    is_direct: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    source_manifest: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    lockfile_source: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    purl: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    license_spdx: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    license_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    license_source: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    license_risk: Mapped[str] = mapped_column(String(40), nullable=False, default="UNKNOWN")
    latest_version: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    update_type: Mapped[str] = mapped_column(String(30), nullable=False, default="UNKNOWN")
    extraction_confidence: Mapped[str] = mapped_column(String(20), nullable=False, default="HIGH")
    last_checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    snapshot: Mapped["DependencySnapshot"] = relationship("DependencySnapshot", back_populates="dependencies")
    vulnerabilities: Mapped[List["DependencyVulnerability"]] = relationship(
        "DependencyVulnerability", back_populates="dependency", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_repo_deps_snap_eco", "snapshot_id", "ecosystem"),
    )


class DependencyRelationship(Base):
    __tablename__ = "dependency_relationships"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    snapshot_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("dependency_snapshots.id", ondelete="CASCADE"), nullable=False, index=True
    )
    parent_dependency_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("repository_dependencies.id", ondelete="CASCADE"), nullable=True, index=True
    )
    child_dependency_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("repository_dependencies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    relationship_type: Mapped[str] = mapped_column(String(20), nullable=False, default="DIRECT")

    snapshot: Mapped["DependencySnapshot"] = relationship("DependencySnapshot", back_populates="relationships")


class VulnerabilityAdvisory(Base):
    """Persistent cache of external advisories (e.g., OSV.dev)."""

    __tablename__ = "vulnerability_advisories"

    advisory_id: Mapped[str] = mapped_column(String(128), primary_key=True, nullable=False)
    cve_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    ghsa_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    ecosystem: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    package_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="UNKNOWN", index=True)
    cvss_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    affected_ranges_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    fixed_version: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    references_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    published_at: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    modified_at: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="OSV.dev")
    raw_payload_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    cached_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False, index=True)


class DependencyVulnerability(Base):
    __tablename__ = "dependency_vulnerabilities"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    snapshot_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("dependency_snapshots.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dependency_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("repository_dependencies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    advisory_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("vulnerability_advisories.advisory_id", ondelete="CASCADE"), nullable=False, index=True
    )
    match_status: Mapped[str] = mapped_column(String(40), nullable=False, default="AFFECTED_RESOLVED")
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="UNKNOWN", index=True)
    fixed_version: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    reachability_note: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="Affected version matched statically. Runtime reachability of the vulnerable code path was not verified.",
    )

    snapshot: Mapped["DependencySnapshot"] = relationship("DependencySnapshot", back_populates="vulnerabilities")
    dependency: Mapped["RepositoryDependency"] = relationship("RepositoryDependency", back_populates="vulnerabilities")
    advisory: Mapped["VulnerabilityAdvisory"] = relationship("VulnerabilityAdvisory")
