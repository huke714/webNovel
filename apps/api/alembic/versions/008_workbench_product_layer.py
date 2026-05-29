"""Add product-layer workbench records.

Revision ID: 008_workbench_product_layer
Revises: 007_character_states_deprecated
Create Date: 2026-05-24

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "008_workbench_product_layer"
down_revision = "007_character_states_deprecated"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_operation_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("books.id"), nullable=False),
        sa.Column("chapter_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chapters.id"), nullable=True),
        sa.Column("generation_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("generation_runs.id"), nullable=True),
        sa.Column("operation_type", sa.String(length=50), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="completed"),
        sa.Column("product_label", sa.String(length=100), nullable=False, server_default=""),
        sa.Column("audit_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("token_usage", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("model_id", sa.String(length=100), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_ai_operation_runs_book_id", "ai_operation_runs", ["book_id"])
    op.create_index("ix_ai_operation_runs_chapter_id", "ai_operation_runs", ["chapter_id"])
    op.create_index("ix_ai_operation_runs_generation_run_id", "ai_operation_runs", ["generation_run_id"])
    op.create_index("ix_ai_operation_runs_operation_type", "ai_operation_runs", ["operation_type"])
    op.create_index("ix_ai_operation_runs_status", "ai_operation_runs", ["status"])

    op.create_table(
        "chapter_context_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("books.id"), nullable=False),
        sa.Column("chapter_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chapters.id"), nullable=False),
        sa.Column("operation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ai_operation_runs.id"), nullable=True),
        sa.Column("context_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("context_hash", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("version", sa.String(length=50), nullable=False, server_default="context-v1"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_chapter_context_snapshots_book_id", "chapter_context_snapshots", ["book_id"])
    op.create_index("ix_chapter_context_snapshots_chapter_id", "chapter_context_snapshots", ["chapter_id"])
    op.create_index("ix_chapter_context_snapshots_context_hash", "chapter_context_snapshots", ["context_hash"])
    op.create_index("ix_chapter_context_snapshots_operation_id", "chapter_context_snapshots", ["operation_id"])

    op.create_table(
        "novel_diagnosis_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("books.id"), nullable=False),
        sa.Column("chapter_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chapters.id"), nullable=True),
        sa.Column("operation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ai_operation_runs.id"), nullable=True),
        sa.Column("report_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="completed"),
        sa.Column("score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_novel_diagnosis_reports_book_id", "novel_diagnosis_reports", ["book_id"])
    op.create_index("ix_novel_diagnosis_reports_chapter_id", "novel_diagnosis_reports", ["chapter_id"])
    op.create_index("ix_novel_diagnosis_reports_operation_id", "novel_diagnosis_reports", ["operation_id"])
    op.create_index("ix_novel_diagnosis_reports_status", "novel_diagnosis_reports", ["status"])

    op.create_table(
        "chapter_continuity_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("books.id"), nullable=False),
        sa.Column("chapter_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chapters.id"), nullable=False),
        sa.Column("operation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ai_operation_runs.id"), nullable=True),
        sa.Column("chapter_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("snapshot_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("source", sa.String(length=50), nullable=False, server_default="manual_save"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_chapter_continuity_snapshots_book_id", "chapter_continuity_snapshots", ["book_id"])
    op.create_index("ix_chapter_continuity_snapshots_chapter_id", "chapter_continuity_snapshots", ["chapter_id"])
    op.create_index("ix_chapter_continuity_snapshots_chapter_order", "chapter_continuity_snapshots", ["chapter_order"])
    op.create_index("ix_chapter_continuity_snapshots_operation_id", "chapter_continuity_snapshots", ["operation_id"])


def downgrade() -> None:
    op.drop_table("chapter_continuity_snapshots")
    op.drop_table("novel_diagnosis_reports")
    op.drop_table("chapter_context_snapshots")
    op.drop_table("ai_operation_runs")
