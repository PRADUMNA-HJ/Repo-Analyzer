"""part1_intelligence_engine

Revision ID: a1c4e9f20b3d
Revises: 83fb8acd81bc
Create Date: 2026-12-22 19:40:00.000000

Adds snapshot/version metadata and durable job state columns to evaluations,
and creates analysis_findings, architecture_snapshots, and finding_rules tables.
Compatible with both PostgreSQL and SQLite.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a1c4e9f20b3d"
down_revision: Union[str, Sequence[str], None] = "83fb8acd81bc"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _add_column_if_missing(table_name: str, column: sa.Column, existing_cols: set) -> None:
    if column.name not in existing_cols:
        with op.batch_alter_table(table_name) as batch_op:
            batch_op.add_column(column)


def _create_index_if_missing(index_name: str, table_name: str, columns: list, inspector) -> None:
    existing_indexes = {idx["name"] for idx in inspector.get_indexes(table_name)}
    if index_name not in existing_indexes:
        op.create_index(index_name, table_name, columns, unique=False)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # 1. Extend evaluations table safely without dropping or altering existing data
    if "evaluations" in existing_tables:
        existing_cols = {col["name"] for col in inspector.get_columns("evaluations")}

        _add_column_if_missing("evaluations", sa.Column("branch", sa.String(length=100), nullable=True), existing_cols)
        _add_column_if_missing("evaluations", sa.Column("commit_sha", sa.String(length=64), nullable=True), existing_cols)
        _add_column_if_missing(
            "evaluations",
            sa.Column("analyzer_version", sa.String(length=50), server_default="3.1.0", nullable=False),
            existing_cols,
        )
        _add_column_if_missing(
            "evaluations",
            sa.Column("rubric_version", sa.String(length=50), server_default="2.1.0", nullable=False),
            existing_cols,
        )
        _add_column_if_missing(
            "evaluations",
            sa.Column("ruleset_version", sa.String(length=50), server_default="1.0.0", nullable=False),
            existing_cols,
        )
        _add_column_if_missing(
            "evaluations",
            sa.Column("architecture_summary", sa.JSON(), nullable=True),
            existing_cols,
        )
        _add_column_if_missing(
            "evaluations",
            sa.Column("job_status", sa.String(length=32), server_default="COMPLETED", nullable=False),
            existing_cols,
        )
        _add_column_if_missing("evaluations", sa.Column("job_stage", sa.String(length=50), nullable=True), existing_cols)
        _add_column_if_missing(
            "evaluations",
            sa.Column("job_progress", sa.Integer(), server_default="100", nullable=False),
            existing_cols,
        )
        _add_column_if_missing("evaluations", sa.Column("job_error", sa.Text(), nullable=True), existing_cols)
        _add_column_if_missing("evaluations", sa.Column("claimed_by", sa.String(length=100), nullable=True), existing_cols)

        # Re-inspect indexes after column additions
        inspector = sa.inspect(bind)
        _create_index_if_missing("ix_evaluations_commit_sha", "evaluations", ["commit_sha"], inspector)
        _create_index_if_missing("ix_evaluations_job_status", "evaluations", ["job_status"], inspector)

    # 2. analysis_findings table
    if "analysis_findings" not in existing_tables:
        op.create_table(
            "analysis_findings",
            sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
            sa.Column(
                "analysis_id",
                sa.String(length=36),
                sa.ForeignKey("evaluations.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("project_id", sa.String(length=255), nullable=True),
            sa.Column("repository_name", sa.String(length=255), nullable=True),
            sa.Column("rule_id", sa.String(length=100), nullable=False),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("category", sa.String(length=64), nullable=False),
            sa.Column("pillar", sa.String(length=64), nullable=False),
            sa.Column("severity", sa.String(length=20), nullable=False),
            sa.Column("confidence", sa.String(length=20), server_default="HIGH", nullable=False),
            sa.Column("file_path", sa.String(length=500), nullable=True),
            sa.Column("start_line", sa.Integer(), nullable=True),
            sa.Column("end_line", sa.Integer(), nullable=True),
            sa.Column("symbol_name", sa.String(length=255), nullable=True),
            sa.Column("evidence_summary", sa.Text(), nullable=False),
            sa.Column("redacted_excerpt", sa.Text(), nullable=True),
            sa.Column("recommendation", sa.Text(), nullable=False),
            sa.Column("remediation_guidance", sa.Text(), nullable=False),
            sa.Column("status", sa.String(length=30), server_default="OPEN", nullable=False),
            sa.Column("fingerprint", sa.String(length=64), nullable=False),
            sa.Column("metadata_json", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_analysis_findings_analysis_id", "analysis_findings", ["analysis_id"])
        op.create_index("ix_analysis_findings_project_id", "analysis_findings", ["project_id"])
        op.create_index("ix_analysis_findings_repository_name", "analysis_findings", ["repository_name"])
        op.create_index("ix_analysis_findings_rule_id", "analysis_findings", ["rule_id"])
        op.create_index("ix_analysis_findings_category", "analysis_findings", ["category"])
        op.create_index("ix_analysis_findings_pillar", "analysis_findings", ["pillar"])
        op.create_index("ix_analysis_findings_severity", "analysis_findings", ["severity"])
        op.create_index("ix_analysis_findings_file_path", "analysis_findings", ["file_path"])
        op.create_index("ix_analysis_findings_status", "analysis_findings", ["status"])
        op.create_index("ix_analysis_findings_fingerprint", "analysis_findings", ["fingerprint"])
        op.create_index("ix_findings_analysis_severity", "analysis_findings", ["analysis_id", "severity"])
        op.create_index("ix_findings_analysis_pillar", "analysis_findings", ["analysis_id", "pillar"])
        op.create_index("ix_findings_repo_fingerprint", "analysis_findings", ["repository_name", "fingerprint"])

    # 3. architecture_snapshots table
    if "architecture_snapshots" not in existing_tables:
        op.create_table(
            "architecture_snapshots",
            sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
            sa.Column(
                "analysis_id",
                sa.String(length=36),
                sa.ForeignKey("evaluations.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("project_id", sa.String(length=255), nullable=True),
            sa.Column("repository_name", sa.String(length=255), nullable=False),
            sa.Column("default_branch", sa.String(length=100), server_default="main", nullable=False),
            sa.Column("commit_sha", sa.String(length=64), nullable=True),
            sa.Column("analyzer_version", sa.String(length=50), server_default="3.1.0", nullable=False),
            sa.Column("nodes_json", sa.JSON(), nullable=False),
            sa.Column("edges_json", sa.JSON(), nullable=False),
            sa.Column("stats_json", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_architecture_snapshots_analysis_id", "architecture_snapshots", ["analysis_id"])
        op.create_index("ix_architecture_snapshots_project_id", "architecture_snapshots", ["project_id"])
        op.create_index("ix_architecture_snapshots_repository_name", "architecture_snapshots", ["repository_name"])
        op.create_index("ix_architecture_snapshots_commit_sha", "architecture_snapshots", ["commit_sha"])
        op.create_index("ix_arch_snap_analysis_repo", "architecture_snapshots", ["analysis_id", "repository_name"])

    # 4. finding_rules catalog table
    if "finding_rules" not in existing_tables:
        op.create_table(
            "finding_rules",
            sa.Column("rule_id", sa.String(length=100), primary_key=True, nullable=False),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("category", sa.String(length=64), nullable=False),
            sa.Column("pillar", sa.String(length=64), nullable=False),
            sa.Column("default_severity", sa.String(length=20), nullable=False),
            sa.Column("default_confidence", sa.String(length=20), server_default="HIGH", nullable=False),
            sa.Column("ruleset_version", sa.String(length=50), server_default="1.0.0", nullable=False),
            sa.Column("is_active", sa.Integer(), server_default="1", nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_finding_rules_category", "finding_rules", ["category"])
        op.create_index("ix_finding_rules_pillar", "finding_rules", ["pillar"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "finding_rules" in existing_tables:
        op.drop_table("finding_rules")
    if "architecture_snapshots" in existing_tables:
        op.drop_table("architecture_snapshots")
    if "analysis_findings" in existing_tables:
        op.drop_table("analysis_findings")

    if "evaluations" in existing_tables:
        existing_indexes = {idx["name"] for idx in inspector.get_indexes("evaluations")}
        for idx_name in ("ix_evaluations_commit_sha", "ix_evaluations_job_status"):
            if idx_name in existing_indexes:
                op.drop_index(idx_name, table_name="evaluations")

        existing_cols = {col["name"] for col in inspector.get_columns("evaluations")}
        with op.batch_alter_table("evaluations") as batch_op:
            for col in (
                "claimed_by",
                "job_error",
                "job_progress",
                "job_stage",
                "job_status",
                "architecture_summary",
                "ruleset_version",
                "rubric_version",
                "analyzer_version",
                "commit_sha",
                "branch",
            ):
                if col in existing_cols:
                    batch_op.drop_column(col)
