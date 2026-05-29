"""generation_runs scene_plan_id / beat_plan_id FK

Revision ID: 006_generation_runs_nse
Revises: 005
Create Date: 2026-05-22

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "006_generation_runs_nse"
down_revision = "005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "generation_runs",
        sa.Column("scene_plan_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "generation_runs",
        sa.Column("beat_plan_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_generation_runs_scene_plan_id",
        "generation_runs",
        "scene_plans",
        ["scene_plan_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_generation_runs_beat_plan_id",
        "generation_runs",
        "beat_plans",
        ["beat_plan_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_generation_runs_beat_plan_id", "generation_runs", type_="foreignkey")
    op.drop_constraint("fk_generation_runs_scene_plan_id", "generation_runs", type_="foreignkey")
    op.drop_column("generation_runs", "beat_plan_id")
    op.drop_column("generation_runs", "scene_plan_id")
