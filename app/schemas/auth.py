from datetime import datetime

from pydantic import BaseModel, Field


class UserResponse(BaseModel):
    id: int
    full_name: str
    email: str
    role: str
    is_active: bool
    must_change_password: bool = False


class TokenResponse(BaseModel):
    access_token: str | None = None
    token_type: str = "bearer"
    expires_in: int | None = None
    user: UserResponse
    mfa_required: bool = False
    mfa_setup_required: bool = False
    mfa_ticket: str | None = None
    recovery_codes: list[str] | None = None


class MFASetupRequest(BaseModel):
    mfa_ticket: str = Field(min_length=20, max_length=2048)


class MFAVerifyRequest(BaseModel):
    mfa_ticket: str = Field(min_length=20, max_length=2048)
    code: str = Field(min_length=6, max_length=32)


class MFASetupResponse(BaseModel):
    issuer: str
    account: str
    manual_secret: str
    qr_code_data_uri: str
    message: str


class MFAStatusResponse(BaseModel):
    enabled: bool
    role: str
    required: bool = False
    recovery_codes_remaining: int = 0


class MFAOptionalSetupRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)


class MFAOptionalEnableRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    code: str = Field(min_length=6, max_length=32)


class MFAOptionalDisableRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    code: str = Field(min_length=6, max_length=32)


class MFAOptionalEnableResponse(BaseModel):
    enabled: bool
    recovery_codes: list[str]
    message: str


class SessionResponse(BaseModel):
    session_id: str
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None = None
    ip_address: str | None = None
    user_agent: str | None = None
    is_current: bool = False


class LogoutResponse(BaseModel):
    message: str


class AuditEventResponse(BaseModel):
    id: int
    user_id: int | None = None
    user_name: str | None = None
    user_email: str | None = None
    event_type: str
    success: bool
    ip_address: str | None = None
    user_agent: str | None = None
    details_json: str | None = None
    created_at: datetime


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=72)
