"""Support multiple supplier pricelists per project

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-03
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "pricelist_uploads",
        sa.Column(
            "supplier_label",
            sa.String(255),
            nullable=False,
            server_default="",
        ),
    )
    op.add_column(
        "pricelist_matches",
        sa.Column(
            "pricelist_upload_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("pricelist_uploads.id", ondelete="CASCADE"),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_pricelist_matches_pricelist_upload_id",
        "pricelist_matches",
        ["pricelist_upload_id"],
    )
    op.add_column(
        "pricelist_matches",
        sa.Column(
            "is_selected",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )


def downgrade() -> None:
    op.drop_column("pricelist_matches", "is_selected")
    op.drop_index("ix_pricelist_matches_pricelist_upload_id", table_name="pricelist_matches")
    op.drop_column("pricelist_matches", "pricelist_upload_id")
    op.drop_column("pricelist_uploads", "supplier_label")
