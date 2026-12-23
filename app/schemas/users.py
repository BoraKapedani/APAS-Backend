from pydantic import BaseModel, ConfigDict, Field, field_validator


class UserCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=160)
    password: str | None = Field(default=None, min_length=12, max_length=72)
    role_name: str = Field(min_length=1, max_length=40)

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Full name is required.")
        return value

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: str) -> str:
        value = value.strip().lower()
        if "@" not in value or value.startswith("@") or value.endswith("@"):
            raise ValueError("Enter a valid email address.")
        return value

    @field_validator("role_name")
    @classmethod
    def clean_role_name(cls, value: str) -> str:
        return value.strip()


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    email: str | None = Field(default=None, min_length=5, max_length=160)

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("Full name cannot be empty.")
        return value

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip().lower()
        if "@" not in value or value.startswith("@") or value.endswith("@"):
            raise ValueError("Enter a valid email address.")
        return value


class UserStatusUpdate(BaseModel):
    is_active: bool


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: str
    role: str
    is_active: bool
    must_change_password: bool = False


class AccountCreatedResponse(BaseModel):
    id: int
    full_name: str
    email: str
    role: str
    is_active: bool = False
    activation_url: str | None = None
    message: str


class ProvisionUserRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=160)
    role_name: str = Field(pattern="^(Student|Professor)$")
    program_id: int | None = Field(default=None, gt=0)
    student_number: str | None = Field(default=None, min_length=1, max_length=30)
    enrollment_year: int | None = Field(default=None, ge=1900, le=2100)
    department_id: int | None = Field(default=None, gt=0)

    @field_validator("full_name")
    @classmethod
    def clean_provision_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Full name is required.")
        return value

    @field_validator("email")
    @classmethod
    def clean_provision_email(cls, value: str) -> str:
        value = value.strip().lower()
        if "@" not in value or value.startswith("@") or value.endswith("@"):
            raise ValueError("Enter a valid email address.")
        return value

    @field_validator("student_number")
    @classmethod
    def clean_student_number(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None


class AccountCreatedResponse(BaseModel):
    id: int
    full_name: str
    email: str
    role: str
    is_active: bool = False
    activation_url: str | None = None
    message: str


class ProvisionedAccountResponse(BaseModel):
    id: int
    full_name: str
    email: str
    role: str
    is_active: bool = False
    activation_url: str | None = None
    message: str


class StudentImportAccount(BaseModel):
    id: int
    full_name: str
    email: str
    student_number: str
    is_active: bool = False
    activation_url: str | None = None


class StudentImportResponse(BaseModel):
    imported: int
    accounts: list[StudentImportAccount]
    message: str


class AccountActivationRequest(BaseModel):
    token: str = Field(min_length=32, max_length=256)
    new_password: str = Field(min_length=12, max_length=72)


class AccountActivationResponse(BaseModel):
    message: str
