"""part3_hackathon_pr_reports

Revision ID: c4a8d1e72f9b
Revises: b7e2d4a91c5f
Create Date: 2026-12-22 21:05:00.000000

Adds tables for:
- Hackathon Evaluation Workspace (9 tables)
- GitHub PR Quality Gate (5 tables)
- Shareable Public Reports (1 table)
Compatible with both PostgreSQL and SQLite.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "c4a8d1e72f9b"
down_revision: Union[str, Sequence[str], None] = "b7e2d4a91c5f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    existing = set(sa.inspect(bind).get_table_names())

    if "hackathons" not in existing:
        op.create_table(
            "hackathons",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("name", sa.String(255), nullable=False),
            sa.Column("description", sa.Text(), server_default="", nullable=False),
            sa.Column("theme", sa.String(255), nullable=True),
            sa.Column("problem_statement", sa.Text(), nullable=True),
            sa.Column("organizer_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("start_date", sa.DateTime(timezone=True), nullable=False),
            sa.Column("end_date", sa.DateTime(timezone=True), nullable=False),
            sa.Column("submission_start", sa.DateTime(timezone=True), nullable=True),
            sa.Column("submission_deadline", sa.DateTime(timezone=True), nullable=False),
            sa.Column("evaluation_start", sa.DateTime(timezone=True), nullable=True),
            sa.Column("evaluation_deadline", sa.DateTime(timezone=True), nullable=True),
            sa.Column("publication_date", sa.DateTime(timezone=True), nullable=True),
            sa.Column("status", sa.String(40), server_default="DRAFT", nullable=False),
            sa.Column("is_public", sa.Boolean(), server_default=sa.text("1"), nullable=False),
            sa.Column("max_team_size", sa.Integer(), server_default="4", nullable=False),
            sa.Column("allow_multi_team", sa.Boolean(), server_default=sa.text("0"), nullable=False),
            sa.Column("blind_judging", sa.Boolean(), server_default=sa.text("0"), nullable=False),
            sa.Column("rubric_version", sa.String(32), server_default="1.0.0", nullable=False),
            sa.Column("rubric_json", sa.JSON(), nullable=False),
            sa.Column("submission_rules", sa.Text(), nullable=True),
            sa.Column("composite_config_json", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_hackathons_status", "hackathons", ["status"])
        op.create_index("ix_hackathons_organizer_user_id", "hackathons", ["organizer_user_id"])

    if "hackathon_teams" not in existing:
        op.create_table(
            "hackathon_teams",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("hackathon_id", sa.String(36), sa.ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False),
            sa.Column("name", sa.String(200), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("leader_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("hackathon_id", "name", name="uq_team_hackathon_name"),
        )
        op.create_index("ix_hackathon_teams_hackathon_id", "hackathon_teams", ["hackathon_id"])
        op.create_index("ix_hackathon_teams_leader_user_id", "hackathon_teams", ["leader_user_id"])

    if "team_members" not in existing:
        op.create_table(
            "team_members",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("team_id", sa.String(36), sa.ForeignKey("hackathon_teams.id", ondelete="CASCADE"), nullable=False),
            sa.Column("hackathon_id", sa.String(36), sa.ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False),
            sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("role", sa.String(30), server_default="MEMBER", nullable=False),
            sa.Column("status", sa.String(30), server_default="ACTIVE", nullable=False),
            sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("team_id", "user_id", name="uq_team_member_unique"),
        )
        op.create_index("ix_team_members_team_id", "team_members", ["team_id"])
        op.create_index("ix_team_members_hackathon_id", "team_members", ["hackathon_id"])
        op.create_index("ix_team_members_user_id", "team_members", ["user_id"])

    if "project_submissions" not in existing:
        op.create_table(
            "project_submissions",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("hackathon_id", sa.String(36), sa.ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False),
            sa.Column("team_id", sa.String(36), sa.ForeignKey("hackathon_teams.id", ondelete="CASCADE"), nullable=False),
            sa.Column("project_name", sa.String(255), nullable=False),
            sa.Column("short_description", sa.Text(), server_default="", nullable=False),
            sa.Column("problem_statement", sa.Text(), nullable=True),
            sa.Column("proposed_solution", sa.Text(), nullable=True),
            sa.Column("innovation_description", sa.Text(), nullable=True),
            sa.Column("tech_stack", sa.JSON(), nullable=False),
            sa.Column("github_url", sa.String(500), nullable=False),
            sa.Column("live_demo_url", sa.String(500), nullable=True),
            sa.Column("presentation_url", sa.String(500), nullable=True),
            sa.Column("video_url", sa.String(500), nullable=True),
            sa.Column("current_version", sa.Integer(), server_default="1", nullable=False),
            sa.Column("status", sa.String(32), server_default="SUBMITTED", nullable=False),
            sa.Column("latest_analysis_id", sa.String(36), sa.ForeignKey("evaluations.id", ondelete="SET NULL"), nullable=True),
            sa.Column("latest_commit_sha", sa.String(64), nullable=True),
            sa.Column("latest_branch", sa.String(100), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_project_submissions_hackathon_id", "project_submissions", ["hackathon_id"])
        op.create_index("ix_project_submissions_team_id", "project_submissions", ["team_id"])
        op.create_index("ix_project_submissions_status", "project_submissions", ["status"])

    if "submission_versions" not in existing:
        op.create_table(
            "submission_versions",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("submission_id", sa.String(36), sa.ForeignKey("project_submissions.id", ondelete="CASCADE"), nullable=False),
            sa.Column("version_number", sa.Integer(), nullable=False),
            sa.Column("github_url", sa.String(500), nullable=False),
            sa.Column("branch", sa.String(100), nullable=True),
            sa.Column("commit_sha", sa.String(64), nullable=True),
            sa.Column("project_snapshot_json", sa.JSON(), nullable=False),
            sa.Column("analysis_id", sa.String(36), sa.ForeignKey("evaluations.id", ondelete="SET NULL"), nullable=True),
            sa.Column("submitted_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_submission_versions_submission_id", "submission_versions", ["submission_id"])

    if "reviewer_assignments" not in existing:
        op.create_table(
            "reviewer_assignments",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("hackathon_id", sa.String(36), sa.ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False),
            sa.Column("submission_id", sa.String(36), sa.ForeignKey("project_submissions.id", ondelete="CASCADE"), nullable=False),
            sa.Column("reviewer_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("status", sa.String(30), server_default="ASSIGNED", nullable=False),
            sa.Column("conflict_declared", sa.Boolean(), server_default=sa.text("0"), nullable=False),
            sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("submission_id", "reviewer_user_id", name="uq_assignment_sub_reviewer"),
        )
        op.create_index("ix_reviewer_assignments_hackathon_id", "reviewer_assignments", ["hackathon_id"])
        op.create_index("ix_reviewer_assignments_submission_id", "reviewer_assignments", ["submission_id"])
        op.create_index("ix_reviewer_assignments_reviewer_user_id", "reviewer_assignments", ["reviewer_user_id"])

    if "reviewer_evaluations" not in existing:
        op.create_table(
            "reviewer_evaluations",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("hackathon_id", sa.String(36), sa.ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False),
            sa.Column("submission_id", sa.String(36), sa.ForeignKey("project_submissions.id", ondelete="CASCADE"), nullable=False),
            sa.Column("reviewer_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("rubric_version", sa.String(32), server_default="1.0.0", nullable=False),
            sa.Column("criterion_scores_json", sa.JSON(), nullable=False),
            sa.Column("weighted_score", sa.Float(), server_default="0.0", nullable=False),
            sa.Column("comments", sa.Text(), nullable=True),
            sa.Column("strengths", sa.Text(), nullable=True),
            sa.Column("weaknesses", sa.Text(), nullable=True),
            sa.Column("recommendations", sa.Text(), nullable=True),
            sa.Column("status", sa.String(20), server_default="DRAFT", nullable=False),
            sa.Column("finalized_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("submission_id", "reviewer_user_id", name="uq_review_sub_reviewer"),
        )
        op.create_index("ix_reviewer_evaluations_hackathon_id", "reviewer_evaluations", ["hackathon_id"])
        op.create_index("ix_reviewer_evaluations_submission_id", "reviewer_evaluations", ["submission_id"])
        op.create_index("ix_reviewer_evaluations_reviewer_user_id", "reviewer_evaluations", ["reviewer_user_id"])
        op.create_index("ix_reviewer_evaluations_status", "reviewer_evaluations", ["status"])

    if "evaluation_audit_logs" not in existing:
        op.create_table(
            "evaluation_audit_logs",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("hackathon_id", sa.String(36), sa.ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False),
            sa.Column("entity_type", sa.String(64), nullable=False),
            sa.Column("entity_id", sa.String(64), nullable=False),
            sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("action", sa.String(100), nullable=False),
            sa.Column("details_json", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_evaluation_audit_logs_hackathon_id", "evaluation_audit_logs", ["hackathon_id"])
        op.create_index("ix_evaluation_audit_logs_action", "evaluation_audit_logs", ["action"])

    if "published_results" not in existing:
        op.create_table(
            "published_results",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("hackathon_id", sa.String(36), sa.ForeignKey("hackathons.id", ondelete="CASCADE"), nullable=False),
            sa.Column("version_number", sa.Integer(), server_default="1", nullable=False),
            sa.Column("rankings_json", sa.JSON(), nullable=False),
            sa.Column("awards_json", sa.JSON(), nullable=False),
            sa.Column("published_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_published_results_hackathon_id", "published_results", ["hackathon_id"])

    if "github_installations" not in existing:
        op.create_table(
            "github_installations",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("installation_id", sa.Integer(), nullable=False, unique=True),
            sa.Column("account_login", sa.String(255), nullable=False),
            sa.Column("account_type", sa.String(50), server_default="Organization", nullable=False),
            sa.Column("repositories_json", sa.JSON(), nullable=False),
            sa.Column("status", sa.String(30), server_default="ACTIVE", nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_github_installations_installation_id", "github_installations", ["installation_id"], unique=True)

    if "github_webhook_deliveries" not in existing:
        op.create_table(
            "github_webhook_deliveries",
            sa.Column("delivery_id", sa.String(128), primary_key=True),
            sa.Column("event_type", sa.String(64), nullable=False),
            sa.Column("action", sa.String(64), nullable=True),
            sa.Column("repository_full_name", sa.String(255), nullable=True),
            sa.Column("status", sa.String(32), server_default="PROCESSED", nullable=False),
            sa.Column("outcome_message", sa.Text(), nullable=True),
            sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_github_webhook_deliveries_event_type", "github_webhook_deliveries", ["event_type"])
        op.create_index("ix_github_webhook_deliveries_repository_full_name", "github_webhook_deliveries", ["repository_full_name"])

    if "quality_gate_policies" not in existing:
        op.create_table(
            "quality_gate_policies",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("scope", sa.String(30), server_default="PLATFORM", nullable=False),
            sa.Column("repository_full_name", sa.String(255), nullable=True, unique=True),
            sa.Column("min_score", sa.Float(), server_default="6.0", nullable=False),
            sa.Column("max_new_high_findings", sa.Integer(), server_default="0", nullable=False),
            sa.Column("block_new_critical", sa.Boolean(), server_default=sa.text("1"), nullable=False),
            sa.Column("max_security_regression", sa.Float(), server_default="0.5", nullable=False),
            sa.Column("mode", sa.String(20), server_default="WARNING", nullable=False),
            sa.Column("require_completed_analysis", sa.Boolean(), server_default=sa.text("1"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_quality_gate_policies_scope", "quality_gate_policies", ["scope"])

    if "pull_request_records" not in existing:
        op.create_table(
            "pull_request_records",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("repository_full_name", sa.String(255), nullable=False),
            sa.Column("pr_number", sa.Integer(), nullable=False),
            sa.Column("title", sa.String(500), server_default="", nullable=False),
            sa.Column("author_login", sa.String(255), nullable=True),
            sa.Column("base_branch", sa.String(128), server_default="main", nullable=False),
            sa.Column("base_sha", sa.String(64), nullable=False),
            sa.Column("head_branch", sa.String(128), nullable=False),
            sa.Column("head_sha", sa.String(64), nullable=False),
            sa.Column("is_fork", sa.Boolean(), server_default=sa.text("0"), nullable=False),
            sa.Column("pr_state", sa.String(24), server_default="open", nullable=False),
            sa.Column("latest_gate_status", sa.String(24), server_default="PENDING", nullable=False),
            sa.Column("latest_analysis_id", sa.String(36), nullable=True),
            sa.Column("comment_id", sa.Integer(), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("repository_full_name", "pr_number", name="uq_pr_repo_number"),
        )
        op.create_index("ix_pull_request_records_repository_full_name", "pull_request_records", ["repository_full_name"])
        op.create_index("ix_pull_request_records_head_sha", "pull_request_records", ["head_sha"])
        op.create_index("ix_pull_request_records_latest_gate_status", "pull_request_records", ["latest_gate_status"])

    if "pull_request_analyses" not in existing:
        op.create_table(
            "pull_request_analyses",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("pull_request_id", sa.String(36), sa.ForeignKey("pull_request_records.id", ondelete="CASCADE"), nullable=False),
            sa.Column("base_sha", sa.String(64), nullable=False),
            sa.Column("head_sha", sa.String(64), nullable=False),
            sa.Column("base_analysis_id", sa.String(36), nullable=True),
            sa.Column("head_analysis_id", sa.String(36), nullable=True),
            sa.Column("gate_outcome", sa.String(24), server_default="PENDING", nullable=False),
            sa.Column("policy_snapshot_json", sa.JSON(), nullable=False),
            sa.Column("summary_json", sa.JSON(), nullable=False),
            sa.Column("check_run_id", sa.Integer(), nullable=True),
            sa.Column("is_stale", sa.Boolean(), server_default=sa.text("0"), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_pull_request_analyses_pull_request_id", "pull_request_analyses", ["pull_request_id"])
        op.create_index("ix_pull_request_analyses_head_sha", "pull_request_analyses", ["head_sha"])

    if "shareable_reports" not in existing:
        op.create_table(
            "shareable_reports",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
            sa.Column("token_prefix", sa.String(12), nullable=False),
            sa.Column("analysis_id", sa.String(36), sa.ForeignKey("evaluations.id", ondelete="CASCADE"), nullable=False),
            sa.Column("hackathon_submission_id", sa.String(36), sa.ForeignKey("project_submissions.id", ondelete="SET NULL"), nullable=True),
            sa.Column("owner_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("title", sa.String(255), nullable=False),
            sa.Column("visibility", sa.String(24), server_default="LINK_ONLY", nullable=False),
            sa.Column("visible_sections_json", sa.JSON(), nullable=False),
            sa.Column("selected_finding_ids_json", sa.JSON(), nullable=False),
            sa.Column("include_reviewer_comments", sa.Boolean(), server_default=sa.text("0"), nullable=False),
            sa.Column("commit_sha", sa.String(64), nullable=True),
            sa.Column("rubric_version", sa.String(32), server_default="2.1.0", nullable=False),
            sa.Column("report_version", sa.Integer(), server_default="1", nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("access_count", sa.Integer(), server_default="0", nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_shareable_reports_token_hash", "shareable_reports", ["token_hash"], unique=True)
        op.create_index("ix_shareable_reports_analysis_id", "shareable_reports", ["analysis_id"])
        op.create_index("ix_shareable_reports_visibility", "shareable_reports", ["visibility"])


def downgrade() -> None:
    bind = op.get_bind()
    existing = set(sa.inspect(bind).get_table_names())
    for tbl in (
        "shareable_reports",
        "pull_request_analyses",
        "pull_request_records",
        "quality_gate_policies",
        "github_webhook_deliveries",
        "github_installations",
        "published_results",
        "evaluation_audit_logs",
        "reviewer_evaluations",
        "reviewer_assignments",
        "submission_versions",
        "project_submissions",
        "team_members",
        "hackathon_teams",
        "hackathons",
    ):
        if tbl in existing:
            op.drop_table(tbl)
