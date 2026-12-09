"""Gửi email qua SMTP của Gmail (smtp.gmail.com:587, STARTTLS).

Đăng nhập bằng App Password của Google (GMAIL_USER / GMAIL_APP_PASSWORD trong .env),
không dùng mật khẩu Gmail thật. Nội dung email không bao giờ được ghi ra log
(email OTP chứa mã xác nhận).
"""
import logging
import smtplib
import socket
import ssl
from email.header import Header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate, make_msgid

from app.config.config import settings

logger = logging.getLogger("kidspeak.mailer")


class MailSendError(Exception):
    """Không gửi được email. `str(error)` là thông báo thân thiện, hiển thị được cho người dùng."""


def build_message(to: str, subject: str, html: str, text: str) -> MIMEMultipart:
    """Email UTF-8 gồm bản text (dự phòng) và bản HTML — trình đọc mail ưu tiên phần cuối (HTML)."""
    sender = settings.gmail_user
    message = MIMEMultipart("alternative")
    message["Subject"] = str(Header(subject, "utf-8"))
    message["From"] = formataddr((str(Header(settings.mail_from_name, "utf-8")), sender))
    message["To"] = to
    message["Date"] = formatdate(localtime=True)
    message["Message-ID"] = make_msgid(domain=sender.split("@")[-1] if "@" in sender else None)
    message.attach(MIMEText(text, "plain", "utf-8"))
    message.attach(MIMEText(html, "html", "utf-8"))
    return message


def send_email(to: str, subject: str, html: str, text: str) -> None:
    """Gửi một email tới `to`. Lỗi bất kỳ → ghi log (không kèm nội dung) và ném MailSendError."""
    if not settings.gmail_user or not settings.gmail_app_password:
        logger.error("Mailer is not configured: GMAIL_USER / GMAIL_APP_PASSWORD are empty.")
        raise MailSendError("Hệ thống chưa cấu hình gửi email. Vui lòng liên hệ quản trị viên.")

    message = build_message(to, subject, html, text)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=settings.smtp_timeout_seconds) as smtp:
            smtp.ehlo()
            smtp.starttls(context=ssl.create_default_context())
            smtp.ehlo()
            # App Password Google hiển thị dạng "abcd efgh ijkl mnop": bỏ khoảng trắng.
            try:
                smtp.login(settings.gmail_user, settings.gmail_app_password.replace(" ", ""))
            except (smtplib.SMTPAuthenticationError, smtplib.SMTPServerDisconnected) as error:
                # Gmail có lúc ngắt kết nối luôn thay vì trả 535 khi thông tin đăng nhập sai.
                raise smtplib.SMTPAuthenticationError(535, str(error).encode()) from error
            smtp.sendmail(settings.gmail_user, [to], message.as_string())
    except smtplib.SMTPAuthenticationError:
        logger.error(
            "SMTP login failed for the sender account: check GMAIL_USER / GMAIL_APP_PASSWORD "
            "(must be a 16-letter Google App Password, not the Gmail password)."
        )
        raise MailSendError("Không gửi được email do lỗi cấu hình máy chủ thư. Vui lòng thử lại sau.") from None
    except smtplib.SMTPRecipientsRefused:
        logger.error("SMTP server refused the recipient address.")
        raise MailSendError("Địa chỉ email của tài khoản không nhận được thư. Vui lòng liên hệ quản trị viên.") from None
    except (smtplib.SMTPException, OSError, socket.timeout) as error:  # mất mạng, timeout, SMTP lỗi…
        logger.error("Could not send email via SMTP: %s", type(error).__name__)
        raise MailSendError("Không gửi được email lúc này. Vui lòng kiểm tra kết nối và thử lại sau.") from None
