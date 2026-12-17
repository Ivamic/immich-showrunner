# SPDX-License-Identifier: AGPL-3.0-or-later
"""An album whose slideshow choices were changed on the page: its slideshows are drawn before
those drawn again only for new rules (D-142).

Revision ID: 0022
Revises: 0021
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "album_slideshow",
        sa.Column("prompt", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("album_slideshow", "prompt")
