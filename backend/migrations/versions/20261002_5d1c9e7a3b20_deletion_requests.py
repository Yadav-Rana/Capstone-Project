"""deletion_requests: users asking for their account to be erased

Revision ID: 5d1c9e7a3b20
Revises: 2f6a8c4d1e57
Create Date: 2026-10-02 10:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '5d1c9e7a3b20'
down_revision: Union[str, None] = '2f6a8c4d1e57'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'deletion_requests',
        sa.Column('id', postgresql.UUID(as_uuid=True),
                  server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('user_id', sa.String(length=64), nullable=False),
        sa.Column('email', sa.Text(), nullable=True),
        sa.Column('reason', sa.String(length=24), nullable=False),
        sa.Column('note', sa.Text(), nullable=True),
        sa.Column('status', sa.String(length=16),
                  server_default=sa.text("'open'"), nullable=False),
        sa.Column('notified_status', sa.String(length=16), nullable=True),
        sa.Column('notify_attempts', sa.Integer(),
                  server_default=sa.text('0'), nullable=False),
        sa.Column('notify_error', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True),
                  server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True),
                  server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("status in ('open','withdrawn','done')",
                           name=op.f('ck_deletion_requests_status')),
        sa.CheckConstraint(
            "reason in ('privacy','not_useful','hard_to_use','other_app',"
            "'other')", name=op.f('ck_deletion_requests_reason')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_deletion_requests')),
    )
    op.create_index(op.f('ix_deletion_requests_user_id'), 'deletion_requests',
                    ['user_id'], unique=False)
    op.create_index('uq_deletion_requests_open', 'deletion_requests',
                    ['user_id'], unique=True,
                    postgresql_where=sa.text("status = 'open'"))


def downgrade() -> None:
    op.drop_index('uq_deletion_requests_open', table_name='deletion_requests',
                  postgresql_where=sa.text("status = 'open'"))
    op.drop_index(op.f('ix_deletion_requests_user_id'),
                  table_name='deletion_requests')
    op.drop_table('deletion_requests')
