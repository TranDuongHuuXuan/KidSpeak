"""add tts_provider to vocabularies

Revision ID: b1c2d3e4f5a6
Revises: a9b8c7d6e5f4
Create Date: 2026-11-30 11:00:00.000000
"""
from alembic import op
import sqlalchemy as sa

revision = 'b1c2d3e4f5a6'
down_revision = 'a9b8c7d6e5f4'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'vocabularies',
        sa.Column('tts_provider', sa.String(50), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('vocabularies', 'tts_provider')
