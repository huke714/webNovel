"""narrative state engine

Revision ID: 004
Revises: 003
Create Date: 2026-05-22

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "story_runtime_states",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("books.id"), nullable=False),
        sa.Column("version", sa.String(50), server_default="nse-v1", nullable=False),
        sa.Column("state_data", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("book_id", name="uq_story_runtime_states_book_id"),
    )
    op.create_index("ix_story_runtime_states_book_id", "story_runtime_states", ["book_id"])

    op.create_table(
        "character_state_machines",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("books.id"), nullable=False),
        sa.Column("character_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("characters.id"), nullable=False),
        sa.Column("state_data", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("transition_rules", postgresql.JSONB(), server_default="[]", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("book_id", "character_id", name="uq_character_state_machines_book_character"),
    )
    op.create_index("ix_character_state_machines_book_id", "character_state_machines", ["book_id"])
    op.create_index("ix_character_state_machines_character_id", "character_state_machines", ["character_id"])

    op.create_table(
        "character_relationship_states",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("books.id"), nullable=False),
        sa.Column("source_character_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("characters.id"), nullable=True),
        sa.Column("target_character_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("characters.id"), nullable=True),
        sa.Column("relation_key", sa.String(300), nullable=False),
        sa.Column("relation_data", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("book_id", "relation_key", name="uq_character_relationship_states_book_key"),
    )
    op.create_index("ix_character_relationship_states_book_id", "character_relationship_states", ["book_id"])
    op.create_index("ix_character_relationship_states_relation_key", "character_relationship_states", ["relation_key"])

    op.create_table(
        "story_timeline_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("books.id"), nullable=False),
        sa.Column("chapter_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chapters.id"), nullable=True),
        sa.Column("chapter_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("timeline_data", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("source", sa.String(30), server_default="runtime", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_story_timeline_snapshots_book_id", "story_timeline_snapshots", ["book_id"])

    op.create_table(
        "story_arc_states",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("books.id"), nullable=False),
        sa.Column("arc_key", sa.String(120), nullable=False),
        sa.Column("arc_name", sa.String(200), server_default="", nullable=False),
        sa.Column("arc_data", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("book_id", "arc_key", name="uq_story_arc_states_book_key"),
    )
    op.create_index("ix_story_arc_states_book_id", "story_arc_states", ["book_id"])
    op.create_index("ix_story_arc_states_arc_key", "story_arc_states", ["arc_key"])

    op.create_table(
        "scene_plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("books.id"), nullable=False),
        sa.Column("chapter_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chapters.id"), nullable=False),
        sa.Column("plan_data", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("status", sa.String(30), server_default="planned", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_scene_plans_book_id", "scene_plans", ["book_id"])
    op.create_index("ix_scene_plans_chapter_id", "scene_plans", ["chapter_id"])

    op.create_table(
        "beat_plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("books.id"), nullable=False),
        sa.Column("chapter_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chapters.id"), nullable=False),
        sa.Column("scene_plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("scene_plans.id"), nullable=True),
        sa.Column("plan_data", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("status", sa.String(30), server_default="planned", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_beat_plans_book_id", "beat_plans", ["book_id"])
    op.create_index("ix_beat_plans_chapter_id", "beat_plans", ["chapter_id"])

    op.create_table(
        "foreshadow_graph_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("books.id"), nullable=False),
        sa.Column("chapter_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chapters.id"), nullable=True),
        sa.Column("chapter_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("graph_data", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("source", sa.String(30), server_default="runtime", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_foreshadow_graph_snapshots_book_id", "foreshadow_graph_snapshots", ["book_id"])

    op.create_table(
        "consistency_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("books.id"), nullable=False),
        sa.Column("chapter_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chapters.id"), nullable=True),
        sa.Column("chapter_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("report_data", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("status", sa.String(30), server_default="passed", nullable=False),
        sa.Column("source", sa.String(30), server_default="gate", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_consistency_reports_book_id", "consistency_reports", ["book_id"])


def downgrade() -> None:
    for index_name, table_name in [
        ("ix_consistency_reports_book_id", "consistency_reports"),
        ("ix_foreshadow_graph_snapshots_book_id", "foreshadow_graph_snapshots"),
        ("ix_beat_plans_chapter_id", "beat_plans"),
        ("ix_beat_plans_book_id", "beat_plans"),
        ("ix_scene_plans_chapter_id", "scene_plans"),
        ("ix_scene_plans_book_id", "scene_plans"),
        ("ix_story_arc_states_arc_key", "story_arc_states"),
        ("ix_story_arc_states_book_id", "story_arc_states"),
        ("ix_story_timeline_snapshots_book_id", "story_timeline_snapshots"),
        ("ix_character_relationship_states_relation_key", "character_relationship_states"),
        ("ix_character_relationship_states_book_id", "character_relationship_states"),
        ("ix_character_state_machines_character_id", "character_state_machines"),
        ("ix_character_state_machines_book_id", "character_state_machines"),
        ("ix_story_runtime_states_book_id", "story_runtime_states"),
    ]:
        op.drop_index(index_name, table_name=table_name)
    for table in [
        "consistency_reports",
        "foreshadow_graph_snapshots",
        "beat_plans",
        "scene_plans",
        "story_arc_states",
        "story_timeline_snapshots",
        "character_relationship_states",
        "character_state_machines",
        "story_runtime_states",
    ]:
        op.drop_table(table)
