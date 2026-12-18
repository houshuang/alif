"""Grammar checks: items with four translations, and the learner's answers.

Revision ID: e4f5a6b7c8d9
Revises: d3e4f5a6b7c8
Create Date: 2026-12-18
"""

from alembic import op
import sqlalchemy as sa

revision = "e4f5a6b7c8d9"
down_revision = "d3e4f5a6b7c8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "grammar_check_items",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("category", sa.String(30), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False, server_default="sentence"),
        sa.Column("arabic_text", sa.Text(), nullable=False, unique=True),
        sa.Column("display_text", sa.Text(), nullable=True),
        sa.Column("options_json", sa.JSON(), nullable=False),
        sa.Column("answer_index", sa.Integer(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("words_json", sa.JSON(), nullable=True),
        sa.Column("batch", sa.String(40), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("retired_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_grammar_check_items_category", "grammar_check_items", ["category"])
    op.create_table(
        "grammar_check_answers",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("item_id", sa.Integer(), sa.ForeignKey("grammar_check_items.id"), nullable=False),
        sa.Column("client_answer_id", sa.String(64), nullable=True, unique=True),
        sa.Column("answered_at", sa.DateTime(), nullable=True),
        sa.Column("chosen_index", sa.Integer(), nullable=False),
        sa.Column("is_correct", sa.Boolean(), nullable=False),
        sa.Column("tashkeel_shown", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("response_ms", sa.Integer(), nullable=True),
    )
    op.create_index("ix_grammar_check_answers_item_id", "grammar_check_answers", ["item_id"])
    op.create_index("ix_grammar_check_answers_answered_at", "grammar_check_answers", ["answered_at"])


def downgrade() -> None:
    op.drop_table("grammar_check_answers")
    op.drop_table("grammar_check_items")
