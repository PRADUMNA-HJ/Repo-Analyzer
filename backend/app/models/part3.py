"""Part 3 SQLAlchemy ORM models: Hackathons, PR Quality Gate, and Shareable Reports."""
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
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _uuid() -> str:
    return str(uuid.uuid4())


# =====================================================================
# A. Hackathon Evaluation Workspace
# =====================================================================

class Hackathon(Base):
    __tablename__ = "hackathons"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    theme: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    problem_statement: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    organizer_user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    start_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    submission_start: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    submission_deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    evaluation_start: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    evaluation_deadline: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    publication_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="DRAFT", index=True)
    is_public: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    max_team_size: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    allow_multi_team: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    blind_judging: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    rubric_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    rubric_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    submission_rules: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    composite_config_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    teams: Mapped[List["HackathonTeam"]] = relationship("HackathonTeam", back_populates="hackathon", cascade="all, delete-orphan")
    submissions: Mapped[List["ProjectSubmission"]] = relationship("ProjectSubmission", back_populates="hackathon", cascade="all, delete-orphan")


class HackathonTeam(Base):
    __tablename__ = "hackathon_teams"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    hackathon_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    leader_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    hackathon: Mapped["Hackathon"] = relationship("Hackathon", back_populates="teams")
    members: Mapped[List["TeamMember"]] = relationship("TeamMember", back_populates="team", cascade="all, delete-orphan")

    __table_args__ = (UniqueConstraint("hackathon_id", "name", name="uq_team_hackathon_name"),)


class TeamMember(Base):
    __tablename__ = "team_members"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    team_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("hackathon_teams.id", ondelete="CASCADE"), nullable=False, index=True
    )
    hackathon_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(30), nullable=False, default="MEMBER")  # LEADER | MEMBER
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="ACTIVE")
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    team: Mapped["HackathonTeam"] = relationship("HackathonTeam", back_populates="members")

    __table_args__ = (UniqueConstraint("team_id", "user_id", name="uq_team_member_unique"),)


class ProjectSubmission(Base):
    __tablename__ = "project_submissions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    hackathon_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    team_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("hackathon_teams.id", ondelete="CASCADE"), nullable=False, index=True
    )
    project_name: Mapped[str] = mapped_column(String(255), nullable=False)
    short_description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    problem_statement: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    proposed_solution: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    innovation_description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    tech_stack: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    github_url: Mapped[str] = mapped_column(String(500), nullable=False)
    live_demo_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    presentation_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    video_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    current_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="SUBMITTED", index=True)
    latest_analysis_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("evaluations.id", ondelete="SET NULL"), nullable=True
    )
    latest_commit_sha: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    latest_branch: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    hackathon: Mapped["Hackathon"] = relationship("Hackathon", back_populates="submissions")
    versions: Mapped[List["SubmissionVersion"]] = relationship(
        "SubmissionVersion", back_populates="submission", cascade="all, delete-orphan", order_by="SubmissionVersion.version_number.desc()"
    )
    assignments: Mapped[List["ReviewerAssignment"]] = relationship(
        "ReviewerAssignment", back_populates="submission", cascade="all, delete-orphan"
    )
    evaluations: Mapped[List["ReviewerEvaluation"]] = relationship(
        "ReviewerEvaluation", back_populates="submission", cascade="all, delete-orphan"
    )


class SubmissionVersion(Base):
    __tablename__ = "submission_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    submission_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("project_submissions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    github_url: Mapped[str] = mapped_column(String(500), nullable=False)
    branch: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    commit_sha: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    project_snapshot_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    analysis_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("evaluations.id", ondelete="SET NULL"), nullable=True
    )
    submitted_by_user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    submission: Mapped["ProjectSubmission"] = relationship("ProjectSubmission", back_populates="versions")


class ReviewerAssignment(Base):
    __tablename__ = "reviewer_assignments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    hackathon_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    submission_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("project_submissions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reviewer_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="ASSIGNED")
    conflict_declared: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    submission: Mapped["ProjectSubmission"] = relationship("ProjectSubmission", back_populates="assignments")

    __table_args__ = (UniqueConstraint("submission_id", "reviewer_user_id", name="uq_assignment_sub_reviewer"),)


class ReviewerEvaluation(Base):
    __tablename__ = "reviewer_evaluations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    hackathon_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    submission_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("project_submissions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reviewer_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rubric_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    criterion_scores_json: Mapped[Dict[str, float]] = mapped_column(JSON, nullable=False, default=dict)
    weighted_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    comments: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    strengths: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    weaknesses: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    recommendations: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT", index=True)  # DRAFT | FINALIZED
    finalized_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    submission: Mapped["ProjectSubmission"] = relationship("ProjectSubmission", back_populates="evaluations")

    __table_args__ = (UniqueConstraint("submission_id", "reviewer_user_id", name="uq_review_sub_reviewer"),)


class EvaluationAuditLog(Base):
    __tablename__ = "evaluation_audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    hackathon_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    details_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class PublishedResult(Base):
    __tablename__ = "published_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    hackathon_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    rankings_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    awards_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    published_by_user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


# =====================================================================
# B. GitHub PR Quality Gate
# =====================================================================

class GitHubInstallation(Base):
    __tablename__ = "github_installations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    installation_id: Mapped[int] = mapped_column(Integer, unique=True, nullable=False, index=True)
    account_login: Mapped[str] = mapped_column(String(255), nullable=False)
    account_type: Mapped[str] = mapped_column(String(50), nullable=False, default="Organization")
    repositories_json: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


class GitHubWebhookDelivery(Base):
    __tablename__ = "github_webhook_deliveries"

    delivery_id: Mapped[str] = mapped_column(String(128), primary_key=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    action: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    repository_full_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PROCESSED")
    outcome_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class QualityGatePolicy(Base):
    __tablename__ = "quality_gate_policies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    scope: Mapped[str] = mapped_column(String(30), nullable=False, default="PLATFORM", index=True)  # PLATFORM | REPOSITORY
    repository_full_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, unique=True, index=True)
    min_score: Mapped[float] = mapped_column(Float, nullable=False, default=6.0)
    max_new_high_findings: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    block_new_critical: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    max_security_regression: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    mode: Mapped[str] = mapped_column(String(20), nullable=False, default="WARNING")  # PASS | WARNING | BLOCKING
    require_completed_analysis: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


class PullRequestRecord(Base):
    __tablename__ = "pull_request_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    repository_full_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    pr_number: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    author_login: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    base_branch: Mapped[str] = mapped_column(String(128), nullable=False, default="main")
    base_sha: Mapped[str] = mapped_column(String(64), nullable=False)
    head_branch: Mapped[str] = mapped_column(String(128), nullable=False)
    head_sha: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    is_fork: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    pr_state: Mapped[str] = mapped_column(String(24), nullable=False, default="open")
    latest_gate_status: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING", index=True)
    latest_analysis_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    comment_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    analyses: Mapped[List["PullRequestAnalysis"]] = relationship(
        "PullRequestAnalysis", back_populates="pull_request", cascade="all, delete-orphan", order_by="PullRequestAnalysis.created_at.desc()"
    )

    __table_args__ = (UniqueConstraint("repository_full_name", "pr_number", name="uq_pr_repo_number"),)


class PullRequestAnalysis(Base):
    __tablename__ = "pull_request_analyses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    pull_request_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("pull_request_records.id", ondelete="CASCADE"), nullable=False, index=True
    )
    base_sha: Mapped[str] = mapped_column(String(64), nullable=False)
    head_sha: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    base_analysis_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    head_analysis_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    gate_outcome: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING")  # PASS | WARNING | FAIL | ERROR
    policy_snapshot_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    summary_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    check_run_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    is_stale: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    pull_request: Mapped["PullRequestRecord"] = relationship("PullRequestRecord", back_populates="analyses")


# =====================================================================
# C. Shareable Public Reports
# =====================================================================

class ShareableReport(Base):
    __tablename__ = "shareable_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    token_prefix: Mapped[str] = mapped_column(String(12), nullable=False)
    analysis_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("evaluations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    hackathon_submission_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("project_submissions.id", ondelete="SET NULL"), nullable=True
    )
    owner_user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    visibility: Mapped[str] = mapped_column(String(24), nullable=False, default="LINK_ONLY", index=True)
    visible_sections_json: Mapped[Dict[str, bool]] = mapped_column(JSON, nullable=False, default=dict)
    selected_finding_ids_json: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    include_reviewer_comments: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    commit_sha: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    rubric_version: Mapped[str] = mapped_column(String(32), nullable=False, default="2.1.0")
    report_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    access_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
