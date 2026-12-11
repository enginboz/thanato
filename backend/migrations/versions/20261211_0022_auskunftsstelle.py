"""Behörden: gibt Auskunft zum beauftragten Bestattungsinstitut

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-11
"""

import sqlalchemy as sa
from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "organisation",
        sa.Column(
            "auskunft_bestattungsinstitut", sa.Boolean(), server_default="false", nullable=False
        ),
    )


def downgrade() -> None:
    op.drop_column("organisation", "auskunft_bestattungsinstitut")
