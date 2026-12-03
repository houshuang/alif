"""Add misread to confusion_attempts: a wrong cloze answer the learner says came from misreading the sentence.

Revision ID: b1c2d3e4f5a6
Revises: a7b8c9d0e1f2
Create Date: 2026-12-03
"""

from alembic import op
import sqlalchemy as sa

revision = "b1c2d3e4f5a6"
down_revision = "a7b8c9d0e1f2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("confusion_attempts") as batch:
        batch.add_column(sa.Column("misread", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    with op.batch_alter_table("confusion_attempts") as batch:
        batch.drop_column("misread")
