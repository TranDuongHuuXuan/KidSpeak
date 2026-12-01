"""add approval_status and rejection_reason to vocabularies

Revision ID: a9b8c7d6e5f4
Revises: c52030e97514
Create Date: 2026-11-30 10:00:00.000000
"""
from alembic import op
import sqlalchemy as sa

revision = 'a9b8c7d6e5f4'
down_revision = 'c52030e97514'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'vocabularies',
        sa.Column(
            'approval_status',
            sa.String(20),
            nullable=False,
            server_default='pending',
        ),
    )
    op.add_column(
        'vocabularies',
        sa.Column('rejection_reason', sa.Text(), nullable=True),
    )
    # Remove server_default so new rows must supply value explicitly
    op.alter_column('vocabularies', 'approval_status', server_default=None)


def downgrade() -> None:
    op.drop_column('vocabularies', 'rejection_reason')
    op.drop_column('vocabularies', 'approval_status')
