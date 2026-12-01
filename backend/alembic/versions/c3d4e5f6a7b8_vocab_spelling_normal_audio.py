"""add spelling/normal audio fields to vocabularies

Revision ID: c3d4e5f6a7b8
Revises: b1c2d3e4f5a6
Create Date: 2026-12-01 10:00:00.000000

Mỗi từ vựng có 2 audio độc lập: spelling (đánh vần) và normal (đọc thường).
Dữ liệu cũ: audio hiện có (đọc thường) được chuyển sang normal_audio_*;
spelling để "pending" → Admin bấm "Tạo lại audio" để bổ sung.
audio_status (tổng hợp) chỉ "ready" khi cả hai đều ready.
"""
from alembic import op
import sqlalchemy as sa

revision = 'c3d4e5f6a7b8'
down_revision = 'b1c2d3e4f5a6'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'vocabularies',
        sa.Column('spelling_audio_status', sa.String(20), nullable=False, server_default='pending'),
    )
    op.add_column(
        'vocabularies',
        sa.Column('spelling_audio_object_key', sa.String(500), nullable=True),
    )
    op.add_column(
        'vocabularies',
        sa.Column('normal_audio_status', sa.String(20), nullable=False, server_default='pending'),
    )
    op.add_column(
        'vocabularies',
        sa.Column('normal_audio_object_key', sa.String(500), nullable=True),
    )

    # Audio cũ (một file đọc thường) → normal audio.
    op.execute(
        """
        UPDATE vocabularies
        SET normal_audio_status = 'ready',
            normal_audio_object_key = audio_object_key
        WHERE audio_status = 'ready' AND audio_object_key IS NOT NULL
        """
    )
    op.execute(
        """
        UPDATE vocabularies
        SET normal_audio_status = 'failed'
        WHERE audio_status = 'failed'
        """
    )
    # Chưa có spelling → trạng thái tổng hợp không còn "ready".
    # is_active của bài học KHÔNG bị đổi ở đây; sẽ được tính lại khi tạo audio.
    op.execute(
        """
        UPDATE vocabularies
        SET audio_status = 'pending'
        WHERE audio_status = 'ready'
        """
    )


def downgrade() -> None:
    # Khôi phục trạng thái tổng hợp theo file normal (định nghĩa cũ: 1 file).
    op.execute(
        """
        UPDATE vocabularies
        SET audio_status = 'ready',
            audio_object_key = normal_audio_object_key
        WHERE normal_audio_status = 'ready' AND normal_audio_object_key IS NOT NULL
        """
    )
    op.drop_column('vocabularies', 'normal_audio_object_key')
    op.drop_column('vocabularies', 'normal_audio_status')
    op.drop_column('vocabularies', 'spelling_audio_object_key')
    op.drop_column('vocabularies', 'spelling_audio_status')
