from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.security import validate_password_strength
from app.models.enums import UserRole, UserStatus


class RegisterRequest(BaseModel):
    email: EmailStr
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


class LoginRequest(BaseModel):
    email: EmailStr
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
    created_at: datetime

    model_config = {"from_attributes": True}


class RegistrationOut(UserOut):
    # Local demo only; never expose verification tokens in production.
    demo_verification_token: str | None = None
