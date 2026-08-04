"""dynamic multilingual foundation

Revision ID: 20260802_0002
Revises: 20260802_0001
Create Date: 2026-08-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260802_0002"
down_revision: str | None = "20260802_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "languages",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("language_code", sa.String(length=32), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("native_name", sa.String(length=120), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("length(trim(language_code)) > 0", name="ck_languages_code_not_empty"),
        sa.CheckConstraint("length(trim(display_name)) > 0", name="ck_languages_display_name_not_empty"),
        sa.CheckConstraint("length(trim(native_name)) > 0", name="ck_languages_native_name_not_empty"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("language_code"),
    )
    op.create_index("ix_languages_language_code", "languages", ["language_code"])

    op.create_table(
        "language_pairs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("source_language_id", sa.Integer(), nullable=False),
        sa.Column("target_language_id", sa.Integer(), nullable=False),
        sa.Column("display_name", sa.String(length=240), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "source_language_id <> target_language_id",
            name="ck_language_pairs_source_target_distinct",
        ),
        sa.CheckConstraint("length(trim(display_name)) > 0", name="ck_language_pairs_display_name_not_empty"),
        sa.ForeignKeyConstraint(["source_language_id"], ["languages.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["target_language_id"], ["languages.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_language_id",
            "target_language_id",
            name="uq_language_pairs_source_target",
        ),
    )
    op.create_index(
        "ix_language_pairs_source_language_id",
        "language_pairs",
        ["source_language_id"],
    )
    op.create_index(
        "ix_language_pairs_target_language_id",
        "language_pairs",
        ["target_language_id"],
    )
    op.create_index(
        "ix_language_pairs_source_target",
        "language_pairs",
        ["source_language_id", "target_language_id"],
    )

    op.create_table(
        "vocabulary_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("language_pair_id", sa.Integer(), nullable=False),
        sa.Column("source_text", sa.Text(), nullable=False),
        sa.Column("canonical_target_text", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("length(trim(source_text)) > 0", name="ck_vocabulary_items_source_text_not_empty"),
        sa.CheckConstraint(
            "length(trim(canonical_target_text)) > 0",
            name="ck_vocabulary_items_canonical_target_text_not_empty",
        ),
        sa.ForeignKeyConstraint(["language_pair_id"], ["language_pairs.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_vocabulary_items_language_pair_id",
        "vocabulary_items",
        ["language_pair_id"],
    )
    op.create_index(
        "ix_vocabulary_items_language_pair_active",
        "vocabulary_items",
        ["language_pair_id", "is_active"],
    )
    op.create_index(
        "uq_vocabulary_items_active_exact_text",
        "vocabulary_items",
        ["language_pair_id", "source_text", "canonical_target_text"],
        unique=True,
        sqlite_where=sa.text("is_active = 1"),
    )


def downgrade() -> None:
    op.drop_index("uq_vocabulary_items_active_exact_text", table_name="vocabulary_items")
    op.drop_index("ix_vocabulary_items_language_pair_active", table_name="vocabulary_items")
    op.drop_index("ix_vocabulary_items_language_pair_id", table_name="vocabulary_items")
    op.drop_table("vocabulary_items")

    op.drop_index("ix_language_pairs_source_target", table_name="language_pairs")
    op.drop_index("ix_language_pairs_target_language_id", table_name="language_pairs")
    op.drop_index("ix_language_pairs_source_language_id", table_name="language_pairs")
    op.drop_table("language_pairs")

    op.drop_index("ix_languages_language_code", table_name="languages")
    op.drop_table("languages")
