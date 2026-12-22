"""part2_developer_intelligence

Revision ID: b7e2d4a91c5f
Revises: a1c4e9f20b3d
Create Date: 2026-12-22 20:00:00.000000

Adds tables for:
- Intelligent Improvement Planner
- AI Repository Mentor conversations & messages
- Dependency & Security Intelligence (SCA + OSV advisory cache)
Compatible with both PostgreSQL and SQLite.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "b7e2d4a91c5f"
down_revision: Union[str, Sequence[str], None] = "a1c4e9f20b3d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())

    # 1. Improvement Planner tables
    if "improvement_plans" not in existing:
        op.create_table(
            "improvement_plans",
            sa.Column("id", sa.String(36), primary_key=True, nullable=False),
            sa.Column("analysis_id", sa.String(36), sa.ForeignKey("evaluations.id", ondelete="CASCADE"), nullable=False),
            sa.Column("repository_name", sa.String(255), nullable=False),
            sa.Column("title", sa.String(255), nullable=False),
            sa.Column("strategy", sa.String(50), server_default="FULL", nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_improvement_plans_analysis_id", "improvement_plans", ["analysis_id"])
        op.create_index("ix_improvement_plans_repository_name", "improvement_plans", ["repository_name"])
        op.create_index("ix_improvement_plans_created_by_user_id", "improvement_plans", ["created_by_user_id"])

    if "improvement_tasks" not in existing:
        op.create_table(
            "improvement_tasks",
            sa.Column("id", sa.String(36), primary_key=True, nullable=False),
            sa.Column("plan_id", sa.String(36), sa.ForeignKey("improvement_plans.id", ondelete="CASCADE"), nullable=False),
            sa.Column("analysis_id", sa.String(36), sa.ForeignKey("evaluations.id", ondelete="CASCADE"), nullable=False),
            sa.Column("repository_name", sa.String(255), nullable=False),
            sa.Column("title", sa.String(255), nullable=False),
            sa.Column("description", sa.Text(), server_default="", nullable=False),
            sa.Column("problem_explanation", sa.Text(), server_default="", nullable=False),
            sa.Column("proposed_solution", sa.Text(), server_default="", nullable=False),
            sa.Column("affected_files", sa.JSON(), nullable=False),
            sa.Column("source_references", sa.JSON(), nullable=False),
            sa.Column("priority", sa.String(20), server_default="MEDIUM", nullable=False),
            sa.Column("priority_score", sa.Float(), server_default="0.0", nullable=False),
            sa.Column("priority_reasoning", sa.Text(), server_default="", nullable=False),
            sa.Column("complexity", sa.String(20), server_default="MEDIUM", nullable=False),
            sa.Column("category", sa.String(64), server_default="maintainability", nullable=False),
            sa.Column("prerequisites", sa.JSON(), nullable=False),
            sa.Column("steps", sa.JSON(), nullable=False),
            sa.Column("acceptance_criteria", sa.JSON(), nullable=False),
            sa.Column("verification_instructions", sa.Text(), server_default="", nullable=False),
            sa.Column("status", sa.String(30), server_default="TODO", nullable=False),
            sa.Column("user_edited", sa.Boolean(), server_default=sa.text("0"), nullable=False),
            sa.Column("user_notes", sa.Text(), nullable=True),
            sa.Column("position", sa.Integer(), server_default="0", nullable=False),
            sa.Column("due_date", sa.DateTime(timezone=True), nullable=True),
            sa.Column("assigned_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_improvement_tasks_plan_id", "improvement_tasks", ["plan_id"])
        op.create_index("ix_improvement_tasks_analysis_id", "improvement_tasks", ["analysis_id"])
        op.create_index("ix_improvement_tasks_repository_name", "improvement_tasks", ["repository_name"])
        op.create_index("ix_improvement_tasks_priority", "improvement_tasks", ["priority"])
        op.create_index("ix_improvement_tasks_priority_score", "improvement_tasks", ["priority_score"])
        op.create_index("ix_improvement_tasks_category", "improvement_tasks", ["category"])
        op.create_index("ix_improvement_tasks_status", "improvement_tasks", ["status"])
        op.create_index("ix_tasks_plan_status", "improvement_tasks", ["plan_id", "status"])
        op.create_index("ix_tasks_plan_priority", "improvement_tasks", ["plan_id", "priority"])

    if "task_findings" not in existing:
        op.create_table(
            "task_findings",
            sa.Column("id", sa.String(36), primary_key=True, nullable=False),
            sa.Column("task_id", sa.String(36), sa.ForeignKey("improvement_tasks.id", ondelete="CASCADE"), nullable=False),
            sa.Column("finding_id", sa.String(36), sa.ForeignKey("analysis_findings.id", ondelete="SET NULL"), nullable=True),
            sa.Column("finding_fingerprint", sa.String(64), nullable=False),
            sa.Column("rule_id", sa.String(100), nullable=False),
            sa.Column("file_path", sa.String(500), nullable=True),
            sa.Column("severity", sa.String(20), server_default="MEDIUM", nullable=False),
        )
        op.create_index("ix_task_findings_task_id", "task_findings", ["task_id"])
        op.create_index("ix_task_findings_finding_id", "task_findings", ["finding_id"])
        op.create_index("ix_task_findings_finding_fingerprint", "task_findings", ["finding_fingerprint"])

    if "task_activity" not in existing:
        op.create_table(
            "task_activity",
            sa.Column("id", sa.String(36), primary_key=True, nullable=False),
            sa.Column("task_id", sa.String(36), sa.ForeignKey("improvement_tasks.id", ondelete="CASCADE"), nullable=False),
            sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("action", sa.String(100), nullable=False),
            sa.Column("details", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_task_activity_task_id", "task_activity", ["task_id"])

    if "task_verifications" not in existing:
        op.create_table(
            "task_verifications",
            sa.Column("id", sa.String(36), primary_key=True, nullable=False),
            sa.Column("task_id", sa.String(36), sa.ForeignKey("improvement_tasks.id", ondelete="CASCADE"), nullable=False),
            sa.Column("verified_against_analysis_id", sa.String(36), sa.ForeignKey("evaluations.id", ondelete="CASCADE"), nullable=False),
            sa.Column("outcome", sa.String(40), nullable=False),
            sa.Column("details", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_task_verifications_task_id", "task_verifications", ["task_id"])
        op.create_index("ix_task_verifications_verified_against_analysis_id", "task_verifications", ["verified_against_analysis_id"])

    # 2. AI Repository Mentor tables
    if "mentor_conversations" not in existing:
        op.create_table(
            "mentor_conversations",
            sa.Column("id", sa.String(36), primary_key=True, nullable=False),
            sa.Column("analysis_id", sa.String(36), sa.ForeignKey("evaluations.id", ondelete="CASCADE"), nullable=False),
            sa.Column("repository_name", sa.String(255), nullable=False),
            sa.Column("commit_sha", sa.String(64), nullable=True),
            sa.Column("title", sa.String(255), server_default="New Repository Chat", nullable=False),
            sa.Column("owner_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("ai_provider", sa.String(50), server_default="gemini", nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_mentor_conversations_analysis_id", "mentor_conversations", ["analysis_id"])
        op.create_index("ix_mentor_conversations_repository_name", "mentor_conversations", ["repository_name"])
        op.create_index("ix_mentor_conversations_owner_user_id", "mentor_conversations", ["owner_user_id"])

    if "mentor_messages" not in existing:
        op.create_table(
            "mentor_messages",
            sa.Column("id", sa.String(36), primary_key=True, nullable=False),
            sa.Column("conversation_id", sa.String(36), sa.ForeignKey("mentor_conversations.id", ondelete="CASCADE"), nullable=False),
            sa.Column("role", sa.String(20), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("citations_json", sa.JSON(), nullable=False),
            sa.Column("provider_used", sa.String(50), nullable=True),
            sa.Column("status", sa.String(30), server_default="COMPLETE", nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_mentor_messages_conversation_id", "mentor_messages", ["conversation_id"])

    # 3. Dependency & Security Intelligence tables
    if "dependency_snapshots" not in existing:
        op.create_table(
            "dependency_snapshots",
            sa.Column("id", sa.String(36), primary_key=True, nullable=False),
            sa.Column("analysis_id", sa.String(36), sa.ForeignKey("evaluations.id", ondelete="CASCADE"), nullable=False),
            sa.Column("repository_name", sa.String(255), nullable=False),
            sa.Column("scan_status", sa.String(32), server_default="COMPLETED", nullable=False),
            sa.Column("manifests_detected", sa.JSON(), nullable=False),
            sa.Column("lockfiles_detected", sa.JSON(), nullable=False),
            sa.Column("total_count", sa.Integer(), server_default="0", nullable=False),
            sa.Column("direct_count", sa.Integer(), server_default="0", nullable=False),
            sa.Column("transitive_count", sa.Integer(), server_default="0", nullable=False),
            sa.Column("outdated_count", sa.Integer(), server_default="0", nullable=False),
            sa.Column("unknown_version_count", sa.Integer(), server_default="0", nullable=False),
            sa.Column("vuln_counts_json", sa.JSON(), nullable=False),
            sa.Column("license_summary_json", sa.JSON(), nullable=False),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_dependency_snapshots_analysis_id", "dependency_snapshots", ["analysis_id"])
        op.create_index("ix_dependency_snapshots_repository_name", "dependency_snapshots", ["repository_name"])
        op.create_index("ix_dependency_snapshots_scan_status", "dependency_snapshots", ["scan_status"])

    if "repository_dependencies" not in existing:
        op.create_table(
            "repository_dependencies",
            sa.Column("id", sa.String(36), primary_key=True, nullable=False),
            sa.Column("snapshot_id", sa.String(36), sa.ForeignKey("dependency_snapshots.id", ondelete="CASCADE"), nullable=False),
            sa.Column("package_name", sa.String(255), nullable=False),
            sa.Column("ecosystem", sa.String(64), nullable=False),
            sa.Column("declared_version", sa.String(128), nullable=True),
            sa.Column("resolved_version", sa.String(128), nullable=True),
            sa.Column("version_range", sa.String(128), nullable=True),
            sa.Column("is_direct", sa.Boolean(), server_default=sa.text("1"), nullable=False),
            sa.Column("source_manifest", sa.String(500), nullable=True),
            sa.Column("lockfile_source", sa.String(500), nullable=True),
            sa.Column("purl", sa.String(500), nullable=True),
            sa.Column("license_spdx", sa.String(128), nullable=True),
            sa.Column("license_name", sa.String(255), nullable=True),
            sa.Column("license_source", sa.String(128), nullable=True),
            sa.Column("license_risk", sa.String(40), server_default="UNKNOWN", nullable=False),
            sa.Column("latest_version", sa.String(128), nullable=True),
            sa.Column("update_type", sa.String(30), server_default="UNKNOWN", nullable=False),
            sa.Column("extraction_confidence", sa.String(20), server_default="HIGH", nullable=False),
            sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_repository_dependencies_snapshot_id", "repository_dependencies", ["snapshot_id"])
        op.create_index("ix_repository_dependencies_package_name", "repository_dependencies", ["package_name"])
        op.create_index("ix_repository_dependencies_ecosystem", "repository_dependencies", ["ecosystem"])
        op.create_index("ix_repo_deps_snap_eco", "repository_dependencies", ["snapshot_id", "ecosystem"])

    if "dependency_relationships" not in existing:
        op.create_table(
            "dependency_relationships",
            sa.Column("id", sa.String(36), primary_key=True, nullable=False),
            sa.Column("snapshot_id", sa.String(36), sa.ForeignKey("dependency_snapshots.id", ondelete="CASCADE"), nullable=False),
            sa.Column("parent_dependency_id", sa.String(36), sa.ForeignKey("repository_dependencies.id", ondelete="CASCADE"), nullable=True),
            sa.Column("child_dependency_id", sa.String(36), sa.ForeignKey("repository_dependencies.id", ondelete="CASCADE"), nullable=False),
            sa.Column("relationship_type", sa.String(20), server_default="DIRECT", nullable=False),
        )
        op.create_index("ix_dependency_relationships_snapshot_id", "dependency_relationships", ["snapshot_id"])
        op.create_index("ix_dependency_relationships_parent_dependency_id", "dependency_relationships", ["parent_dependency_id"])
        op.create_index("ix_dependency_relationships_child_dependency_id", "dependency_relationships", ["child_dependency_id"])

    if "vulnerability_advisories" not in existing:
        op.create_table(
            "vulnerability_advisories",
            sa.Column("advisory_id", sa.String(128), primary_key=True, nullable=False),
            sa.Column("cve_id", sa.String(64), nullable=True),
            sa.Column("ghsa_id", sa.String(64), nullable=True),
            sa.Column("ecosystem", sa.String(64), nullable=False),
            sa.Column("package_name", sa.String(255), nullable=False),
            sa.Column("summary", sa.Text(), server_default="", nullable=False),
            sa.Column("severity", sa.String(20), server_default="UNKNOWN", nullable=False),
            sa.Column("cvss_score", sa.Float(), nullable=True),
            sa.Column("affected_ranges_json", sa.JSON(), nullable=False),
            sa.Column("fixed_version", sa.String(128), nullable=True),
            sa.Column("references_json", sa.JSON(), nullable=False),
            sa.Column("published_at", sa.String(64), nullable=True),
            sa.Column("modified_at", sa.String(64), nullable=True),
            sa.Column("source", sa.String(64), server_default="OSV.dev", nullable=False),
            sa.Column("raw_payload_json", sa.JSON(), nullable=False),
            sa.Column("cached_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_vulnerability_advisories_cve_id", "vulnerability_advisories", ["cve_id"])
        op.create_index("ix_vulnerability_advisories_ghsa_id", "vulnerability_advisories", ["ghsa_id"])
        op.create_index("ix_vulnerability_advisories_ecosystem", "vulnerability_advisories", ["ecosystem"])
        op.create_index("ix_vulnerability_advisories_package_name", "vulnerability_advisories", ["package_name"])
        op.create_index("ix_vulnerability_advisories_severity", "vulnerability_advisories", ["severity"])
        op.create_index("ix_vulnerability_advisories_cached_at", "vulnerability_advisories", ["cached_at"])

    if "dependency_vulnerabilities" not in existing:
        op.create_table(
            "dependency_vulnerabilities",
            sa.Column("id", sa.String(36), primary_key=True, nullable=False),
            sa.Column("snapshot_id", sa.String(36), sa.ForeignKey("dependency_snapshots.id", ondelete="CASCADE"), nullable=False),
            sa.Column("dependency_id", sa.String(36), sa.ForeignKey("repository_dependencies.id", ondelete="CASCADE"), nullable=False),
            sa.Column("advisory_id", sa.String(128), sa.ForeignKey("vulnerability_advisories.advisory_id", ondelete="CASCADE"), nullable=False),
            sa.Column("match_status", sa.String(40), server_default="AFFECTED_RESOLVED", nullable=False),
            sa.Column("severity", sa.String(20), server_default="UNKNOWN", nullable=False),
            sa.Column("fixed_version", sa.String(128), nullable=True),
            sa.Column("reachability_note", sa.Text(), nullable=False),
        )
        op.create_index("ix_dependency_vulnerabilities_snapshot_id", "dependency_vulnerabilities", ["snapshot_id"])
        op.create_index("ix_dependency_vulnerabilities_dependency_id", "dependency_vulnerabilities", ["dependency_id"])
        op.create_index("ix_dependency_vulnerabilities_advisory_id", "dependency_vulnerabilities", ["advisory_id"])
        op.create_index("ix_dependency_vulnerabilities_severity", "dependency_vulnerabilities", ["severity"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())

    for tbl in (
        "dependency_vulnerabilities",
        "vulnerability_advisories",
        "dependency_relationships",
        "repository_dependencies",
        "dependency_snapshots",
        "mentor_messages",
        "mentor_conversations",
        "task_verifications",
        "task_activity",
        "task_findings",
        "improvement_tasks",
        "improvement_plans",
    ):
        if tbl in existing:
            op.drop_table(tbl)
