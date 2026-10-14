"""assumption anchor dates

Revision ID: 4b7e2c91d0aa
Revises: dc1af46676ed
Create Date: 2026-10-14 09:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "4b7e2c91d0aa"
down_revision: str | None = "dc1af46676ed"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "assumption",
        sa.Column(
            "anchor_dates",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            server_default="[]",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("assumption", "anchor_dates")
