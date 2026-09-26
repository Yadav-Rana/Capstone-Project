"""reports.is_deleted: soft delete; one LIVE report per user and file

Revision ID: 7b3e5f1c2a84
Revises: 4d1c7a2e9b10
Create Date: 2026-09-26 18:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '7b3e5f1c2a84'
down_revision: Union[str, None] = '4d1c7a2e9b10'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('reports', sa.Column('is_deleted', sa.Boolean(),
                                       server_default=sa.text('false'),
                                       nullable=False))
    # a deleted report must not block uploading the same file again
    op.drop_constraint('uq_reports_user_id_sha256', 'reports', type_='unique')
    op.create_index('uq_reports_user_id_sha256_live', 'reports',
                    ['user_id', 'sha256'], unique=True,
                    postgresql_where=sa.text('not is_deleted'))


def downgrade() -> None:
    # fails while a user has a deleted and a live copy of one file -
    # resolve those rows first
    op.drop_index('uq_reports_user_id_sha256_live', table_name='reports',
                  postgresql_where=sa.text('not is_deleted'))
    op.create_unique_constraint('uq_reports_user_id_sha256', 'reports',
                                ['user_id', 'sha256'])
    op.drop_column('reports', 'is_deleted')
