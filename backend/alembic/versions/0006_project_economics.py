"""Add tender economics settings to projects

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-03
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "projects",
        sa.Column(
            "target_margin_pct",
            sa.Numeric(5, 2),
            nullable=False,
            server_default="5.00",
        ),
    )
    op.add_column(
        "projects",
        sa.Column(
            "tax_regime",
            sa.String(20),
            nullable=False,
            server_default="osno",
        ),
    )
    op.add_column(
        "projects",
        sa.Column(
            "tax_rate_pct",
            sa.Numeric(5, 2),
            nullable=False,
            server_default="0.00",
        ),
    )
    op.add_column(
        "projects",
        sa.Column(
            "overhead_pct",
            sa.Numeric(5, 2),
            nullable=False,
            server_default="0.00",
        ),
    )
    op.add_column(
        "projects",
        sa.Column(
            "extra_costs",
            sa.Numeric(15, 2),
            nullable=False,
            server_default="0.00",
        ),
    )


def downgrade() -> None:
    op.drop_column("projects", "extra_costs")
    op.drop_column("projects", "overhead_pct")
    op.drop_column("projects", "tax_rate_pct")
    op.drop_column("projects", "tax_regime")
    op.drop_column("projects", "target_margin_pct")
