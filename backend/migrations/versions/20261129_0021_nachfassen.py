"""Institute und Behörden: nachfassen nach … Tagen Verzug

Revision ID: 0021
Revises: 0020
Create Date: 2026-11-29
"""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "stammdaten",
        sa.Column("nachfassen_nach_tagen", sa.Integer(), server_default="14", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("stammdaten", "nachfassen_nach_tagen")
