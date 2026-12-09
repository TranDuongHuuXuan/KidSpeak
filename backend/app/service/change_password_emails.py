"""Nội dung email cho chức năng đổi mật khẩu (HTML + bản text dự phòng)."""
from datetime import datetime, timedelta, timezone
from html import escape

OTP_SUBJECT = "Mã xác nhận đổi mật khẩu"
CHANGED_SUBJECT = "Mật khẩu của bạn vừa được thay đổi"
_VIETNAM_TZ = timezone(timedelta(hours=7))

_WRAPPER = """<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8"><title>{title}</title></head>
<body style="margin:0;padding:24px;background:#f4f2fb;font-family:Arial,Helvetica,sans-serif;color:#1f1a3d;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:520px;margin:0 auto;background:#ffffff;border-radius:16px;">
    <tr><td style="padding:28px 32px;">
      <p style="margin:0 0 4px;font-size:13px;font-weight:bold;color:#6d28d9;">KidSpeak</p>
      {body}
      <p style="margin:28px 0 0;font-size:12px;color:#8a85a3;">Email này được gửi tự động, vui lòng không trả lời.</p>
    </td></tr>
  </table>
</body></html>"""

_WARNING_HTML = (
    '<p style="margin:20px 0 0;padding:12px 14px;border-radius:10px;background:#fff4e5;'
    'font-size:13px;line-height:1.5;color:#8a4b00;">{text}</p>'
)


def otp_email(full_name: str, code: str, expires_minutes: int) -> tuple[str, str, str]:
    """(tiêu đề, html, text) cho email gửi mã OTP."""
    name = full_name.strip() or "bạn"
    warning = "Nếu bạn không yêu cầu đổi mật khẩu, hãy bỏ qua email này và đổi mật khẩu ngay."
    body = f"""
      <h1 style="margin:0 0 16px;font-size:20px;">Xin chào {escape(name)},</h1>
      <p style="margin:0 0 16px;font-size:14px;line-height:1.6;">Bạn vừa yêu cầu đổi mật khẩu tài khoản KidSpeak. Nhập mã dưới đây để xác nhận:</p>
      <p style="margin:0;padding:18px 0;text-align:center;background:#f4f0ff;border-radius:12px;font-family:'Courier New',monospace;font-size:36px;font-weight:bold;letter-spacing:10px;color:#4c1d95;">{escape(code)}</p>
      <p style="margin:16px 0 0;font-size:14px;line-height:1.6;">Mã có hiệu lực trong <strong>{expires_minutes} phút</strong>. Không chia sẻ mã này với bất kỳ ai.</p>
      {_WARNING_HTML.format(text=escape(warning))}"""
    html = _WRAPPER.format(title=escape(OTP_SUBJECT), body=body)
    text = (
        f"Xin chào {name},\n\n"
        "Bạn vừa yêu cầu đổi mật khẩu tài khoản KidSpeak.\n"
        f"Mã xác nhận của bạn: {code}\n"
        f"Mã có hiệu lực trong {expires_minutes} phút. Không chia sẻ mã này với bất kỳ ai.\n\n"
        f"{warning}\n"
    )
    return OTP_SUBJECT, html, text


def password_changed_email(full_name: str, changed_at: datetime) -> tuple[str, str, str]:
    """(tiêu đề, html, text) cho email thông báo mật khẩu đã đổi. changed_at: UTC (naive hoặc aware)."""
    name = full_name.strip() or "bạn"
    if changed_at.tzinfo is None:
        changed_at = changed_at.replace(tzinfo=timezone.utc)
    when = changed_at.astimezone(_VIETNAM_TZ).strftime("%H:%M ngày %d/%m/%Y")
    warning = (
        "Nếu không phải bạn thực hiện, hãy liên hệ quản trị viên KidSpeak ngay để khóa và khôi phục tài khoản."
    )
    body = f"""
      <h1 style="margin:0 0 16px;font-size:20px;">Xin chào {escape(name)},</h1>
      <p style="margin:0 0 12px;font-size:14px;line-height:1.6;"><strong>Mật khẩu của bạn vừa được thay đổi</strong> lúc {escape(when)} (giờ Việt Nam).</p>
      <p style="margin:0;font-size:14px;line-height:1.6;">Các thiết bị khác đang đăng nhập tài khoản này đã được đăng xuất.</p>
      {_WARNING_HTML.format(text=escape(warning))}"""
    html = _WRAPPER.format(title=escape(CHANGED_SUBJECT), body=body)
    text = (
        f"Xin chào {name},\n\n"
        f"Mật khẩu của bạn vừa được thay đổi lúc {when} (giờ Việt Nam).\n"
        "Các thiết bị khác đang đăng nhập tài khoản này đã được đăng xuất.\n\n"
        f"{warning}\n"
    )
    return CHANGED_SUBJECT, html, text


RESET_OTP_SUBJECT = "Mã khôi phục mật khẩu KidSpeak"



def reset_otp_email(full_name: str, code: str, expires_minutes: int) -> tuple[str, str, str]:
    """(tiêu đề, html, text) cho email gửi mã OTP khôi phục mật khẩu (quên mật khẩu)."""
    name = full_name.strip() or "bạn"
    warning = "Nếu bạn không yêu cầu khôi phục mật khẩu, hãy bỏ qua email này — mật khẩu hiện tại vẫn giữ nguyên."
    body = f"""
      <h1 style="margin:0 0 16px;font-size:20px;">Xin chào {escape(name)},</h1>
      <p style="margin:0 0 16px;font-size:14px;line-height:1.6;">Bạn vừa yêu cầu khôi phục mật khẩu tài khoản KidSpeak. Nhập mã dưới đây để tiếp tục đặt mật khẩu mới:</p>
      <p style="margin:0;padding:18px 0;text-align:center;background:#f4f0ff;border-radius:12px;font-family:'Courier New',monospace;font-size:36px;font-weight:bold;letter-spacing:10px;color:#4c1d95;">{escape(code)}</p>
      <p style="margin:16px 0 0;font-size:14px;line-height:1.6;">Mã có hiệu lực trong <strong>{expires_minutes} phút</strong>. Không chia sẻ mã này với bất kỳ ai.</p>
      {_WARNING_HTML.format(text=escape(warning))}"""
    html = _WRAPPER.format(title=escape(RESET_OTP_SUBJECT), body=body)
    text = (
        f"Xin chào {name},\n\n"
        "Bạn vừa yêu cầu khôi phục mật khẩu tài khoản KidSpeak.\n"
        f"Mã xác nhận của bạn: {code}\n"
        f"Mã có hiệu lực trong {expires_minutes} phút. Không chia sẻ mã này với bất kỳ ai.\n\n"
        f"{warning}\n"
    )
    return RESET_OTP_SUBJECT, html, text
