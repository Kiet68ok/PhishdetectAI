import re
from datetime import datetime, timedelta, timezone
from uuid import UUID

import bcrypt
from jose import JWTError, jwt

from app.core.config import settings

PASSWORD_RULE = re.compile(r"^(?=.*[A-Z])(?=.*\d)(?=.*[^A-Za-z0-9]).{8,}$")

# Reject new overlong passwords; bcrypt cannot distinguish their suffixes.
_BCRYPT_MAX_BYTES = 72


def validate_password_strength(password: str) -> bool:
    """UC01 alt-flow 4b: min 8 chars, >=1 uppercase, >=1 digit, >=1 special char."""
    return len(password.encode("utf-8")) <= _BCRYPT_MAX_BYTES and bool(PASSWORD_RULE.fullmatch(password))


def hash_password(password: str) -> str:
    raw = password.encode("utf-8")
    if len(raw) > _BCRYPT_MAX_BYTES:
        raise ValueError("Password must be at most 72 UTF-8 bytes.")
    return bcrypt.hashpw(raw, bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    # Preserve login for existing legacy hashes, which were truncated to 72 bytes.
    try:
        raw = plain_password.encode("utf-8")[:_BCRYPT_MAX_BYTES]
        return bcrypt.checkpw(raw, password_hash.encode("utf-8"))
    except ValueError:
        # JSON can contain unpaired surrogates; malformed credentials or a
        # damaged stored hash must fail authentication, not produce HTTP 500.
        return False


def create_access_token(user_id: UUID, role: str, session_id: UUID) -> str:
    """BR-09: access tokens expire exactly 24h after issuance."""
    expire = datetime.now(timezone.utc) + timedelta(hours=settings.ACCESS_TOKEN_EXPIRE_HOURS)
    payload = {"sub": str(user_id), "role": role, "sid": str(session_id), "purpose": "access", "exp": expire}
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_email_verification_token(user_id: UUID) -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=24)
    payload = {"sub": str(user_id), "purpose": "verify_email", "exp": expire}
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_guest_scan_view_token(scan_id: UUID) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=15)
    payload = {"sub": str(scan_id), "purpose": "guest_scan_view", "exp": expire}
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except JWTError:
        return None
