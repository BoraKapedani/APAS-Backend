from pydantic import BaseModel, Field


class UserResponse(BaseModel):
    id: int
    full_name: str
    email: str
    role: str
    is_active: bool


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
