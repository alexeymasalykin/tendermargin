"""Add nullable material_id FK to smeta_items

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-03
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "smeta_items",
        sa.Column(
            "material_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("materials.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_smeta_items_material_id", "smeta_items", ["material_id"])


def downgrade() -> None:
    op.drop_index("ix_smeta_items_material_id", table_name="smeta_items")
    op.drop_column("smeta_items", "material_id")
