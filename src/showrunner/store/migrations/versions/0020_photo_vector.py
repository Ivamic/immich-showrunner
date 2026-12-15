# SPDX-License-Identifier: AGPL-3.0-or-later
"""The SigLIP 2 vector of each photo and the model it was made with (D-129).

Revision ID: 0020
Revises: 0019
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("photo_look", sa.Column("vector", sa.LargeBinary(), nullable=True))
    op.add_column("photo_look", sa.Column("vector_model", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("photo_look", "vector_model")
    op.drop_column("photo_look", "vector")
