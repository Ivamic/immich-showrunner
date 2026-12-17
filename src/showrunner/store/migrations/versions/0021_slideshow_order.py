# SPDX-License-Identifier: AGPL-3.0-or-later
"""The order of an album's slideshows (by time or by meaning) and whether poor photos are left
out (on unless switched off; off: every photo is shown) (D-141).

Revision ID: 0021
Revises: 0020
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "album_slideshow",
        sa.Column("photo_order", sa.String(16), server_default="time", nullable=False),
    )
    op.add_column(
        "album_slideshow",
        sa.Column("cull", sa.Boolean(), server_default=sa.true(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("album_slideshow", "cull")
    op.drop_column("album_slideshow", "photo_order")
