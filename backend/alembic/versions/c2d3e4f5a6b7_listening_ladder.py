"""Listening Ladder: listening_items, listening_reviews, listening_state.

Revision ID: c2d3e4f5a6b7
Revises: b1c2d3e4f5a6
Create Date: 2026-12-04
"""

from alembic import op
import sqlalchemy as sa

revision = "c2d3e4f5a6b7"
down_revision = "b1c2d3e4f5a6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "listening_items",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("arabic_text", sa.Text(), nullable=False, unique=True),
        sa.Column("english_text", sa.Text(), nullable=False),
        sa.Column("words_json", sa.JSON(), nullable=False),
        sa.Column("features_json", sa.JSON(), nullable=False),
        sa.Column("feature_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("batch", sa.String(40), nullable=True),
        sa.Column("times_heard", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_heard_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("retired_at", sa.DateTime(), nullable=True),
    )
    op.create_table(
        "listening_reviews",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("item_id", sa.Integer(), sa.ForeignKey("listening_items.id"), nullable=False),
        sa.Column("client_review_id", sa.String(64), nullable=True, unique=True),
        sa.Column("reviewed_at", sa.DateTime(), nullable=True),
        sa.Column("outcome", sa.String(20), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("rate", sa.Integer(), nullable=False),
        sa.Column("replays", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("missed_lemma_ids_json", sa.JSON(), nullable=True),
        sa.Column("theta_before", sa.Float(), nullable=False),
        sa.Column("theta_after", sa.Float(), nullable=False),
        sa.Column("difficulty", sa.Float(), nullable=False),
        sa.Column("predicted_p", sa.Float(), nullable=False),
        sa.Column("features_json", sa.JSON(), nullable=False),
        sa.Column("response_ms", sa.Integer(), nullable=True),
    )
    op.create_index("ix_listening_reviews_item_id", "listening_reviews", ["item_id"])
    op.create_index("ix_listening_reviews_reviewed_at", "listening_reviews", ["reviewed_at"])
    op.create_table(
        "listening_state",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("theta", sa.Float(), nullable=False),
        sa.Column("reviews", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("listening_state")
    op.drop_index("ix_listening_reviews_reviewed_at", "listening_reviews")
    op.drop_index("ix_listening_reviews_item_id", "listening_reviews")
    op.drop_table("listening_reviews")
    op.drop_table("listening_items")
