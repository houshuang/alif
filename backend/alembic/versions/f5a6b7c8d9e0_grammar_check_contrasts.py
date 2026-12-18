"""Grammar checks: the Arabic that each wrong option would be.

Revision ID: f5a6b7c8d9e0
Revises: e4f5a6b7c8d9
Create Date: 2026-12-18
"""

from alembic import op
import sqlalchemy as sa

revision = "f5a6b7c8d9e0"
down_revision = "e4f5a6b7c8d9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("grammar_check_items", sa.Column("contrasts_json", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("grammar_check_items", "contrasts_json")
