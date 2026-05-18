"""initial schema

Revision ID: 001
Revises:
Create Date: 2026-05-18

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("hashed_password", sa.String(255), nullable=False),
        sa.Column("display_name", sa.String(100), default=""),
        sa.Column("role", sa.String(50), default="author"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "workspaces",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "model_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("base_model", sa.String(200)),
        sa.Column("adapter_path", sa.String(500), default=""),
        sa.Column("method", sa.String(50), default="lora"),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), default=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "books",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id")),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("workspaces.id"), nullable=True),
        sa.Column("title", sa.String(300)),
        sa.Column("genre", sa.String(100)),
        sa.Column("target_words", sa.Integer()),
        sa.Column("logline", sa.Text()),
        sa.Column("metadata", postgresql.JSONB(), default={}),
        sa.Column("model_version_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("model_versions.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "volumes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("books.id")),
        sa.Column("title", sa.String(200)),
        sa.Column("order_index", sa.Integer(), default=0),
    )
    op.create_table(
        "chapters",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("books.id")),
        sa.Column("volume_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("volumes.id"), nullable=True),
        sa.Column("order_index", sa.Integer(), default=0),
        sa.Column("title", sa.String(300), default=""),
        sa.Column("content", sa.Text(), default=""),
        sa.Column("summary", sa.Text(), default=""),
        sa.Column("outline_snapshot", postgresql.JSONB(), default={}),
        sa.Column("generation_meta", postgresql.JSONB(), default={}),
        sa.Column("status", sa.String(50), default="draft"),
        sa.Column("assigned_to", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "chapter_summaries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("chapter_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chapters.id")),
        sa.Column("summary_text", sa.Text()),
        sa.Column("embedding_id", sa.String(200), nullable=True),
    )
    op.create_table(
        "world_settings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("books.id"), unique=True),
        sa.Column("era_background", sa.Text(), default=""),
        sa.Column("power_system", postgresql.JSONB(), default={}),
        sa.Column("factions", postgresql.JSONB(), default=[]),
        sa.Column("key_rules", postgresql.JSONB(), default=[]),
    )
    op.create_table(
        "characters",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("books.id")),
        sa.Column("name", sa.String(100)),
        sa.Column("appearance", sa.Text(), default=""),
        sa.Column("personality_tags", postgresql.JSONB(), default=[]),
        sa.Column("goals", sa.Text(), default=""),
        sa.Column("golden_finger", sa.Text(), default=""),
        sa.Column("weaknesses", sa.Text(), default=""),
        sa.Column("relations", postgresql.JSONB(), default=[]),
    )
    op.create_table(
        "character_states",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("character_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("characters.id")),
        sa.Column("chapter_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chapters.id")),
        sa.Column("state_data", postgresql.JSONB(), default={}),
    )
    op.create_table(
        "style_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("books.id"), unique=True),
        sa.Column("constraints", postgresql.JSONB(), default={}),
        sa.Column("few_shot_ids", postgresql.JSONB(), default=[]),
    )
    op.create_table(
        "foreshadowings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("books.id")),
        sa.Column("description", sa.Text()),
        sa.Column("status", sa.String(20), default="open"),
        sa.Column("importance", sa.String(20), default="medium"),
        sa.Column("planted_chapter_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chapters.id"), nullable=True),
        sa.Column("resolved_chapter_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chapters.id"), nullable=True),
    )
    op.create_table(
        "generation_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("chapter_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chapters.id")),
        sa.Column("status", sa.String(50), default="pending"),
        sa.Column("retrieved_memory_ids", postgresql.JSONB(), default=[]),
        sa.Column("injected_foreshadowing", postgresql.JSONB(), default=[]),
        sa.Column("raw_llm_json", postgresql.JSONB(), default={}),
        sa.Column("prompt_hash", sa.String(64), default=""),
        sa.Column("model_id", sa.String(100), default=""),
        sa.Column("token_usage", postgresql.JSONB(), default={}),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "example_fragments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("content", sa.Text()),
        sa.Column("scene_tags", postgresql.JSONB(), default=[]),
        sa.Column("emotion_tags", postgresql.JSONB(), default=[]),
        sa.Column("word_count", sa.Integer(), nullable=True),
        sa.Column("technique_annotation", sa.Text(), default=""),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("books.id"), nullable=True),
        sa.Column("embedding_id", sa.String(200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "training_datasets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(200)),
        sa.Column("format", sa.String(50), default="llamafactory"),
        sa.Column("file_path", sa.String(500), nullable=True),
        sa.Column("sample_count", sa.Integer(), default=0),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "training_samples",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("dataset_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("training_datasets.id")),
        sa.Column("fragment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("example_fragments.id"), nullable=True),
        sa.Column("instruction", sa.Text()),
        sa.Column("input_text", sa.Text(), default=""),
        sa.Column("output_text", sa.Text()),
        sa.Column("bad_output", sa.Text(), default=""),
    )
    op.create_table(
        "feedback_annotations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("chapter_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chapters.id")),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id")),
        sa.Column("rating", sa.String(50)),
        sa.Column("span_start", sa.Integer()),
        sa.Column("span_end", sa.Integer()),
        sa.Column("comment", sa.Text(), default=""),
        sa.Column("context_window", postgresql.JSONB(), default={}),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "book_members",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("books.id")),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id")),
        sa.Column("role", sa.String(50), default="editor"),
        sa.Column("assigned_chapter_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chapters.id"), nullable=True),
    )
    op.create_table(
        "inspiration_templates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("category", sa.String(100)),
        sa.Column("title", sa.String(200)),
        sa.Column("content", sa.Text()),
        sa.Column("tags", postgresql.JSONB(), default=[]),
    )


def downgrade() -> None:
    for t in [
        "inspiration_templates",
        "book_members",
        "feedback_annotations",
        "training_samples",
        "training_datasets",
        "example_fragments",
        "generation_runs",
        "foreshadowings",
        "style_profiles",
        "character_states",
        "characters",
        "world_settings",
        "chapter_summaries",
        "chapters",
        "volumes",
        "books",
        "model_versions",
        "workspaces",
        "users",
    ]:
        op.drop_table(t)
