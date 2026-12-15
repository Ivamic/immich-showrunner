# SPDX-License-Identifier: AGPL-3.0-or-later
"""Levelling the horizon (D-134): how each photo is turned and the model that measured it, and
the switch of each album (on unless switched off).

Revision ID: 0019
Revises: 0018
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("photo_look", sa.Column("horizon", JSONB(), nullable=True))
    op.add_column("photo_look", sa.Column("horizon_model", sa.Text(), nullable=True))
    op.add_column(
        "album_slideshow",
        sa.Column("level_horizon", sa.Boolean(), server_default=sa.true(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("album_slideshow", "level_horizon")
    op.drop_column("photo_look", "horizon_model")
    op.drop_column("photo_look", "horizon")
