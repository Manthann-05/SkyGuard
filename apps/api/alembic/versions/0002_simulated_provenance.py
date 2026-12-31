"""Track simulation provenance for stations and derived sensor health.

Revision ID: 0002_simulated_provenance
Revises: 0001_initial_schema
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_simulated_provenance"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "stations",
        sa.Column("simulated", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "sensor_health",
        sa.Column("simulated", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )


def downgrade() -> None:
    op.drop_column("sensor_health", "simulated")
    op.drop_column("stations", "simulated")
