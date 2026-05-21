"""narrative state event log

Revision ID: 005
Revises: 004
Create Date: 2026-05-22

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "005"
down_revision: Union[str, None] = "004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("consistency_reports", sa.Column("runtime_hash", sa.String(64), server_default="", nullable=False))
    op.add_column("consistency_reports", sa.Column("scene_plan_hash", sa.String(64), server_default="", nullable=False))
    op.add_column("consistency_reports", sa.Column("beat_plan_hash", sa.String(64), server_default="", nullable=False))
    op.create_index("ix_consistency_reports_runtime_hash", "consistency_reports", ["runtime_hash"])

    op.create_table(
        "narrative_state_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("books.id"), nullable=False),
        sa.Column("chapter_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chapters.id"), nullable=True),
        sa.Column("chapter_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("event_type", sa.String(50), server_default="mutation", nullable=False),
        sa.Column("source", sa.String(50), server_default="system", nullable=False),
        sa.Column("source_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("generation_runs.id"), nullable=True),
        sa.Column("mutation_hash", sa.String(64), server_default="", nullable=False),
        sa.Column("idempotency_key", sa.String(180), server_default="", nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("superseded_by_event_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("narrative_state_events.id"), nullable=True),
        sa.Column("before_state", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("after_state", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("diff", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("payload", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("status", sa.String(30), server_default="applied", nullable=False),
        sa.Column("error", sa.Text(), server_default="", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("idempotency_key", name="uq_narrative_state_events_idempotency_key"),
    )
    op.create_index("ix_narrative_state_events_book_id", "narrative_state_events", ["book_id"])
    op.create_index("ix_narrative_state_events_chapter_id", "narrative_state_events", ["chapter_id"])
    op.create_index("ix_narrative_state_events_chapter_order", "narrative_state_events", ["chapter_order"])
    op.create_index("ix_narrative_state_events_event_type", "narrative_state_events", ["event_type"])
    op.create_index("ix_narrative_state_events_mutation_hash", "narrative_state_events", ["mutation_hash"])
    op.create_index("ix_narrative_state_events_idempotency_key", "narrative_state_events", ["idempotency_key"])
    op.create_index("ix_narrative_state_events_active", "narrative_state_events", ["active"])
    op.create_index("ix_narrative_state_events_status", "narrative_state_events", ["status"])

    op.create_table(
        "state_mutation_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("event_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("narrative_state_events.id"), nullable=True),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("books.id"), nullable=False),
        sa.Column("chapter_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chapters.id"), nullable=True),
        sa.Column("chapter_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("mutation_hash", sa.String(64), server_default="", nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("applied", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("before_state", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("after_state", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("diff", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("mutation_data", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("status", sa.String(30), server_default="preview", nullable=False),
        sa.Column("error", sa.Text(), server_default="", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_state_mutation_logs_event_id", "state_mutation_logs", ["event_id"])
    op.create_index("ix_state_mutation_logs_book_id", "state_mutation_logs", ["book_id"])
    op.create_index("ix_state_mutation_logs_chapter_id", "state_mutation_logs", ["chapter_id"])
    op.create_index("ix_state_mutation_logs_chapter_order", "state_mutation_logs", ["chapter_order"])
    op.create_index("ix_state_mutation_logs_mutation_hash", "state_mutation_logs", ["mutation_hash"])
    op.create_index("ix_state_mutation_logs_active", "state_mutation_logs", ["active"])
    op.create_index("ix_state_mutation_logs_status", "state_mutation_logs", ["status"])


def downgrade() -> None:
    for index_name, table_name in [
        ("ix_state_mutation_logs_status", "state_mutation_logs"),
        ("ix_state_mutation_logs_active", "state_mutation_logs"),
        ("ix_state_mutation_logs_mutation_hash", "state_mutation_logs"),
        ("ix_state_mutation_logs_chapter_order", "state_mutation_logs"),
        ("ix_state_mutation_logs_chapter_id", "state_mutation_logs"),
        ("ix_state_mutation_logs_book_id", "state_mutation_logs"),
        ("ix_state_mutation_logs_event_id", "state_mutation_logs"),
        ("ix_narrative_state_events_status", "narrative_state_events"),
        ("ix_narrative_state_events_active", "narrative_state_events"),
        ("ix_narrative_state_events_idempotency_key", "narrative_state_events"),
        ("ix_narrative_state_events_mutation_hash", "narrative_state_events"),
        ("ix_narrative_state_events_event_type", "narrative_state_events"),
        ("ix_narrative_state_events_chapter_order", "narrative_state_events"),
        ("ix_narrative_state_events_chapter_id", "narrative_state_events"),
        ("ix_narrative_state_events_book_id", "narrative_state_events"),
    ]:
        op.drop_index(index_name, table_name=table_name)
    op.drop_table("state_mutation_logs")
    op.drop_table("narrative_state_events")
    op.drop_index("ix_consistency_reports_runtime_hash", table_name="consistency_reports")
    op.drop_column("consistency_reports", "beat_plan_hash")
    op.drop_column("consistency_reports", "scene_plan_hash")
    op.drop_column("consistency_reports", "runtime_hash")
