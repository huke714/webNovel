"""character graph snapshots and corrections

Revision ID: 002
Revises: 001
Create Date: 2026-05-20

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "character_graph_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("books.id"), nullable=False),
        sa.Column("chapter_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chapters.id"), nullable=True),
        sa.Column("chapter_order", sa.Integer(), server_default="0"),
        sa.Column("graph_data", postgresql.JSONB(), server_default="{}"),
        sa.Column("source", sa.String(30), server_default="seed"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index(
        "ix_character_graph_snapshots_book_id",
        "character_graph_snapshots",
        ["book_id"],
    )
    op.create_table(
        "character_graph_corrections",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("book_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("books.id"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("source_name", sa.String(100), nullable=False),
        sa.Column("target_name", sa.String(100), nullable=False),
        sa.Column("relation", sa.String(100), nullable=False),
        sa.Column("strength", sa.Integer(), server_default="5"),
        sa.Column("bidirectional", sa.Boolean(), server_default="true"),
        sa.Column("relation_type", sa.String(50), server_default="unknown"),
        sa.Column("reason", sa.Text(), server_default=""),
        sa.Column("chapter_order", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index(
        "ix_character_graph_corrections_book_id",
        "character_graph_corrections",
        ["book_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_character_graph_corrections_book_id", table_name="character_graph_corrections")
    op.drop_table("character_graph_corrections")
    op.drop_index("ix_character_graph_snapshots_book_id", table_name="character_graph_snapshots")
    op.drop_table("character_graph_snapshots")
