"""notifications: translate old English teacher-request notifications to Vietnamese

Revision ID: d3f8b1a6c2e9
Revises: c7e2a9f4d1b8
Create Date: 2026-12-09 12:00:00.000000

Chỉ sửa dữ liệu (không đổi cấu trúc bảng). Các thông báo mới đã được tạo bằng tiếng Việt.
"""
from alembic import op

revision = "d3f8b1a6c2e9"
down_revision = "c7e2a9f4d1b8"
branch_labels = None
depends_on = None

APPROVED_EN = "Congratulations! Your teacher request was approved. Visit your profile to activate your teacher role."
APPROVED_VI = "Chúc mừng! Yêu cầu của bạn đã được duyệt. Vào trang Hồ sơ để kích hoạt vai trò giáo viên."
REJECTED_PREFIX_EN = "Your teacher request was rejected. Reason: "
REJECTED_PREFIX_VI = "Yêu cầu nâng cấp lên giáo viên của bạn bị từ chối. Lý do: "


def _quote(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def upgrade() -> None:
    op.execute(
        "UPDATE notifications SET title = 'Đã nhận yêu cầu làm giáo viên', "
        "content = 'Yêu cầu nâng cấp lên giáo viên của bạn đang chờ quản trị viên xét duyệt.' "
        "WHERE title = 'Teacher request received'"
    )
    op.execute(
        f"UPDATE notifications SET title = 'Yêu cầu làm giáo viên đã được duyệt', content = {_quote(APPROVED_VI)} "
        f"WHERE title = 'Teacher verification result' AND content = {_quote(APPROVED_EN)}"
    )
    op.execute(
        "UPDATE notifications SET title = 'Yêu cầu làm giáo viên bị từ chối', "
        f"content = REPLACE(content, {_quote(REJECTED_PREFIX_EN)}, {_quote(REJECTED_PREFIX_VI)}) "
        f"WHERE title = 'Teacher verification result' AND content LIKE {_quote(REJECTED_PREFIX_EN + '%')}"
    )


def downgrade() -> None:
    # Bản dịch không cần hoàn tác.
    pass
