import bcrypt
import secrets
import string
from datetime import datetime, timedelta, timezone
from app.config.config import settings


def generate_otp(length: int = settings.otp_length) -> str:
    """Generate random OTP code"""
    digits = string.digits
    return ''.join(secrets.choice(digits) for _ in range(length))


def hash_otp(code: str) -> str:
    """Hash OTP using bcrypt"""
    salt = bcrypt.gensalt()
    code_bytes = code.encode('utf-8')
    return bcrypt.hashpw(code_bytes, salt).decode('utf-8')


def verify_otp(code: str, hashed_code: str) -> bool:
    """Verify OTP against hashed code"""
    code_bytes = code.encode('utf-8')
    hashed_bytes = hashed_code.encode('utf-8')
    return bcrypt.checkpw(code_bytes, hashed_bytes)


def get_expiry_time(minutes: int = settings.otp_expiry_time) -> datetime:
    """Get expiry datetime for OTP"""
    return datetime.now(timezone.utc) + timedelta(minutes=minutes)