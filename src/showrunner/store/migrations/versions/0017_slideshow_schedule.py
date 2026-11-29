# SPDX-License-Identifier: AGPL-3.0-or-later
"""The hours slideshows are drawn in: a week of hours (D-114).

Revision ID: 0017
Revises: 0016
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # None: at any hour, as before.
    op.add_column("slideshow_setting", sa.Column("schedule", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("slideshow_setting", "schedule")
