"""stage 1 foundation

Revision ID: 20260802_0001
Revises:
Create Date: 2026-08-02
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20260802_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Stage 1 has no business tables yet.
    op.execute("PRAGMA foreign_keys=ON")


def downgrade() -> None:
    # No schema changes to reverse in Stage 1.
    pass
