"""extracted_items.added_by_user; box nullable for user-added values

Revision ID: 2f6a8c4d1e57
Revises: 7b3e5f1c2a84
Create Date: 2026-09-27 10:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '2f6a8c4d1e57'
down_revision: Union[str, None] = '7b3e5f1c2a84'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('extracted_items', sa.Column('added_by_user', sa.Boolean(),
                                               server_default=sa.text('false'),
                                               nullable=False))
    op.alter_column('extracted_items', 'box',
                    existing_type=postgresql.JSONB(astext_type=sa.Text()),
                    nullable=True)


def downgrade() -> None:
    # user-added values have no box; they cannot survive a NOT NULL box
    op.execute("delete from extracted_items where added_by_user")
    op.alter_column('extracted_items', 'box',
                    existing_type=postgresql.JSONB(astext_type=sa.Text()),
                    nullable=False)
    op.drop_column('extracted_items', 'added_by_user')
