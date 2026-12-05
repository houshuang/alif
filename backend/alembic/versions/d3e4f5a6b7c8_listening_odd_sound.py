"""Easy Listening: the learner can flag a clip whose pronunciation sounds wrong.

Revision ID: d3e4f5a6b7c8
Revises: c2d3e4f5a6b7
Create Date: 2026-12-05
"""

from alembic import op
import sqlalchemy as sa

revision = "d3e4f5a6b7c8"
down_revision = "c2d3e4f5a6b7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("listening_reviews") as batch:
        batch.add_column(sa.Column("odd_sound", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("odd_sound_check_json", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("listening_reviews") as batch:
        batch.drop_column("odd_sound_check_json")
        batch.drop_column("odd_sound")
