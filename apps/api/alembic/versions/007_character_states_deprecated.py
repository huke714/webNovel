"""Mark character_states as deprecated (NSE mutation is canonical writer).

Revision ID: 007_character_states_deprecated
Revises: 006_generation_runs_nse
Create Date: 2026-05-22

"""
from alembic import op

revision = "007_character_states_deprecated"
down_revision = "006_generation_runs_nse"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "COMMENT ON TABLE character_states IS "
        "'DEPRECATED: new chapters should use narrative_state mutation events; table kept for v1 read compat'"
    )


def downgrade() -> None:
    op.execute("COMMENT ON TABLE character_states IS NULL")
