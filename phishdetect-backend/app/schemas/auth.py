from datetime import datetime
from uuid import UUID
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.security import validate_password_strength
from app.models.enums import UserRole, UserStatus


class EmailRequest(BaseModel):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        # Match the existing lower(email) uniqueness rule; preserve dots and + tags.
        return value.strip().lower()


class RegisterRequest(EmailRequest):
    # Cột users.username là String(50) → giới hạn 50 ở đây luôn, nếu không DB báo lỗi 500.
    username: str = Field(min_length=1, max_length=50)
    password: str
    confirm_password: str

    @field_validator("username")
    @classmethod
    def valid_username(cls, value: str) -> str:
        try:
            value.encode("utf-8")
        except UnicodeError:
            raise ValueError("Username must contain valid Unicode text") from None
        if any(ord(character) < 32 or ord(character) == 127 for character in value):
            raise ValueError("Username must not contain control characters")
        if not value.strip():
            raise ValueError("Username cannot be blank")
        return value.strip()

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if not validate_password_strength(v):
            raise ValueError(
                "Password must be at least 8 characters and include an uppercase "
                "letter, a number, and a special character; maximum 72 UTF-8 bytes."
            )
        return v

    @field_validator("confirm_password")
    @classmethod
    def passwords_match(cls, v: str, info):
        if "password" in info.data and v != info.data["password"]:
            raise ValueError("Passwords do not match")
        return v


class LoginRequest(EmailRequest):
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in_hours: int


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=512)

    @field_validator("refresh_token")
    @classmethod
    def valid_token(cls, value: str) -> str:
        try:
            value.encode("utf-8")
        except UnicodeError:
            raise ValueError("Refresh token must contain valid Unicode text") from None
        return value


class LogoutRequest(RefreshRequest):
    pass


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str
    # Refresh token của phiên hiện tại: giữ lại phiên này, đăng xuất mọi phiên khác.
    keep_refresh_token: str | None = None

    @field_validator("keep_refresh_token")
    @classmethod
    def valid_keep_token(cls, value: str | None) -> str | None:
        return RefreshRequest.valid_token(value) if value is not None else None

    @field_validator("new_password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if not validate_password_strength(v):
            raise ValueError(
                "Password must be at least 8 characters and include an uppercase "
                "letter, a number, and a special character; maximum 72 UTF-8 bytes."
            )
        return v


class UserOut(BaseModel):
    id: UUID
    email: str
    username: str
    role: UserRole
    status: UserStatus
    # This is derived from the server-side hash and deliberately never exposes it.
    # The profile UI needs it to distinguish a Google-only account from an
    # account that can perform password re-authentication.
    has_password: bool
    created_at: datetime
    has_password: bool = True

    model_config = {"from_attributes": True}


class RegistrationOut(UserOut):
    delivery_status: Literal["sent", "failed"]
    resend_after_seconds: int


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=43, max_length=43, pattern=r"^[A-Za-z0-9_-]{43}$")


class VerificationMessage(BaseModel):
    message: str
    resend_after_seconds: int = 0


class ForgotPasswordRequest(EmailRequest):
    """An email-only request whose response must not reveal account state."""


class ForgotPasswordMessage(BaseModel):
    message: str
    retry_after_seconds: int = 0


class ResetPasswordRequest(BaseModel):
    # tokens are generated with secrets.token_urlsafe(32): exactly 43 URL-safe
    # characters. Keeping them out of query strings prevents referrer leakage.
    token: str = Field(min_length=43, max_length=43, pattern=r"^[A-Za-z0-9_-]{43}$")
    new_password: str
    confirm_password: str

    @field_validator("new_password")
    @classmethod
    def password_strength(cls, value: str) -> str:
        if not validate_password_strength(value):
            raise ValueError(
                "Password must be at least 8 characters and include an uppercase "
                "letter, a number, and a special character; maximum 72 UTF-8 bytes."
            )
        return value

    @field_validator("confirm_password")
    @classmethod
    def passwords_match(cls, value: str, info):
        if "new_password" in info.data and value != info.data["new_password"]:
            raise ValueError("Passwords do not match")
        return value
