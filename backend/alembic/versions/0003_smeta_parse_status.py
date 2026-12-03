"""Add parse_status and parse_error to smeta_uploads

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-03
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "smeta_uploads",
        sa.Column("parse_status", sa.String(20), nullable=False, server_default="pending"),
    )
    op.add_column(
        "smeta_uploads",
        sa.Column("parse_error", sa.Text, nullable=True),
    )
    op.execute(
        "UPDATE smeta_uploads SET parse_status = 'completed' WHERE parsed_at IS NOT NULL"
    )


def downgrade() -> None:
    op.drop_column("smeta_uploads", "parse_error")
    op.drop_column("smeta_uploads", "parse_status")
