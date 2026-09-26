"""item_reviews.kept_unusual: a value kept past the plausibility warning

Revision ID: 4d1c7a2e9b10
Revises: 9ee934f81a5f
Create Date: 2026-09-26 10:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '4d1c7a2e9b10'
down_revision: Union[str, None] = '9ee934f81a5f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('item_reviews', sa.Column('kept_unusual', sa.Boolean(),
                                            server_default=sa.text('false'),
                                            nullable=False))


def downgrade() -> None:
    op.drop_column('item_reviews', 'kept_unusual')
