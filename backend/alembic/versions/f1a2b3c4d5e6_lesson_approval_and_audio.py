"""lesson approval and audio management

Revision ID: f1a2b3c4d5e6
Revises: dd1cb3374128
Create Date: 2025-01-01 00:00:00.000000
"""
from alembic import op
import sqlalchemy as sa

revision = 'f1a2b3c4d5e6'
down_revision = 'dd1cb3374128'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Lessons table – approval workflow columns
    op.add_column('lessons', sa.Column('approval_status', sa.String(20), nullable=False, server_default='pending'))
    op.add_column('lessons', sa.Column('rejection_reason', sa.Text(), nullable=True))
    op.add_column('lessons', sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('lessons', sa.Column('approved_at', sa.DateTime(), nullable=True))
    op.add_column('lessons', sa.Column('approved_by', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True))

    # Vocabularies table: drop old audio_url, add managed audio fields
    op.drop_column('vocabularies', 'audio_url')
    op.add_column('vocabularies', sa.Column('audio_status', sa.String(20), nullable=False, server_default='pending'))
    op.add_column('vocabularies', sa.Column('audio_object_key', sa.String(500), nullable=True))
    op.add_column('vocabularies', sa.Column('audio_error', sa.Text(), nullable=True))
    op.add_column('vocabularies', sa.Column('audio_generated_at', sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column('vocabularies', 'audio_generated_at')
    op.drop_column('vocabularies', 'audio_error')
    op.drop_column('vocabularies', 'audio_object_key')
    op.drop_column('vocabularies', 'audio_status')
    op.add_column('vocabularies', sa.Column('audio_url', sa.String(500), nullable=True))
    op.drop_column('lessons', 'approved_by')
    op.drop_column('lessons', 'approved_at')
    op.drop_column('lessons', 'is_active')
    op.drop_column('lessons', 'rejection_reason')
    op.drop_column('lessons', 'approval_status')
