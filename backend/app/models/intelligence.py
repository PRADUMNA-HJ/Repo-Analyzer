from datetime import datetime, timezone
import uuid
from typing import Optional, Dict, Any
from sqlalchemy import (
    String,
    Integer,
    DateTime,
    Text,
    JSON,
    ForeignKey,
    Index,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base


class AnalysisFinding(Base):
    """Normalized relational entity for evidence-backed engineering findings."""

    __tablename__ = "analysis_findings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    analysis_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("evaluations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    project_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    repository_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    rule_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    pillar: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    confidence: Mapped[str] = mapped_column(String(20), nullable=False, default="HIGH")
    file_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True, index=True)
    start_line: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    end_line: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    symbol_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    evidence_summary: Mapped[str] = mapped_column(Text, nullable=False)
    redacted_excerpt: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    recommendation: Mapped[str] = mapped_column(Text, nullable=False)
    remediation_guidance: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="OPEN", index=True)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    metadata_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    evaluation: Mapped["Evaluation"] = relationship("Evaluation", back_populates="findings")

    __table_args__ = (
        Index("ix_findings_analysis_severity", "analysis_id", "severity"),
        Index("ix_findings_analysis_pillar", "analysis_id", "pillar"),
        Index("ix_findings_repo_fingerprint", "repository_name", "fingerprint"),
    )


class ArchitectureSnapshot(Base):
    """Persisted immutable architecture graph snapshot for an analyzed repository."""

    __tablename__ = "architecture_snapshots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    analysis_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("evaluations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    project_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    repository_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    default_branch: Mapped[str] = mapped_column(String(100), nullable=False, default="main")
    commit_sha: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    analyzer_version: Mapped[str] = mapped_column(String(50), nullable=False, default="3.1.0")
    nodes_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    edges_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    stats_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    evaluation: Mapped["Evaluation"] = relationship("Evaluation", back_populates="architecture_snapshots")

    __table_args__ = (
        Index("ix_arch_snap_analysis_repo", "analysis_id", "repository_name"),
    )


class FindingRuleMetadata(Base):
    """Catalog metadata for deterministic analysis rules."""

    __tablename__ = "finding_rules"

    rule_id: Mapped[str] = mapped_column(String(100), primary_key=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    pillar: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    default_severity: Mapped[str] = mapped_column(String(20), nullable=False)
    default_confidence: Mapped[str] = mapped_column(String(20), nullable=False, default="HIGH")
    ruleset_version: Mapped[str] = mapped_column(String(50), nullable=False, default="1.0.0")
    is_active: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
