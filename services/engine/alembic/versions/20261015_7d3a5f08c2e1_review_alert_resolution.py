"""review alert resolution

Revision ID: 7d3a5f08c2e1
Revises: 4b7e2c91d0aa
Create Date: 2026-10-15 11:40:00.000000

No review_alert rows exist before this revision (nothing created alerts yet), so the new
NOT NULL `assumption_id` column needs no backfill.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "7d3a5f08c2e1"
down_revision: str | None = "4b7e2c91d0aa"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("review_alert", sa.Column("assumption_id", sa.Uuid(), nullable=False))
    op.add_column(
        "review_alert",
        sa.Column(
            "impacted",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            server_default="[]",
            nullable=False,
        ),
    )
    op.add_column("review_alert", sa.Column("closed_at", sa.DateTime(timezone=True)))
    op.add_column("review_alert", sa.Column("resolution_evidence_id", sa.Uuid()))
    op.add_column("review_alert", sa.Column("resolution_note", sa.String(length=200)))
    op.create_index(op.f("ix_review_alert_assumption_id"), "review_alert", ["assumption_id"])
    op.create_foreign_key(
        op.f("fk_review_alert_resolution_evidence_id_evidence"),
        "review_alert",
        "evidence",
        ["resolution_evidence_id"],
        ["id"],
    )
    op.create_foreign_key(
        op.f("fk_review_alert_assumption_id_assumption"),
        "review_alert",
        "assumption",
        ["assumption_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_review_alert_assumption_id_assumption"), "review_alert", type_="foreignkey"
    )
    op.drop_constraint(
        op.f("fk_review_alert_resolution_evidence_id_evidence"), "review_alert", type_="foreignkey"
    )
    op.drop_index(op.f("ix_review_alert_assumption_id"), table_name="review_alert")
    for column in ("resolution_note", "resolution_evidence_id", "closed_at", "impacted"):
        op.drop_column("review_alert", column)
    op.drop_column("review_alert", "assumption_id")
