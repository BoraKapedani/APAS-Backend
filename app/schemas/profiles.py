from pydantic import BaseModel, ConfigDict, Field


class StudentCreate(BaseModel):
    user_id: int = Field(gt=0)
    program_id: int = Field(gt=0)
    student_number: str = Field(min_length=1, max_length=30)
    enrollment_year: int = Field(ge=1900, le=2100)


class StudentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    full_name: str
    email: str
    program_id: int
    student_number: str
    enrollment_year: int


class ProfessorCreate(BaseModel):
    user_id: int = Field(gt=0)
    department_id: int = Field(gt=0)


class ProfessorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    full_name: str
    email: str
    department_id: int


class StudentProfileMeResponse(BaseModel):
    id: int
    full_name: str
    email: str
    student_number: str
    enrollment_year: int
    program_name: str
    degree_level: str
    department_name: str
    faculty_name: str
    profile_photo_url: str | None = None
    profile_avatar_key: str | None = None


class UserProfileMeResponse(BaseModel):
    id: int
    full_name: str
    email: str
    role_name: str
    profile_avatar_key: str | None = None
    department_name: str | None = None


class StudentAvatarUpdate(BaseModel):
    avatar_key: str | None = Field(default=None, max_length=40)


class StudentUpdate(BaseModel):
    program_id: int = Field(gt=0)
    student_number: str = Field(min_length=1, max_length=30)
    enrollment_year: int = Field(ge=1900, le=2100)


class ProfessorUpdate(BaseModel):
    department_id: int = Field(gt=0)


class AcademicDirectorCreate(BaseModel):
    user_id: int = Field(gt=0)
    department_id: int = Field(gt=0)


class AcademicDirectorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    full_name: str
    email: str
    department_id: int


class AcademicDirectorUpdate(BaseModel):
    department_id: int = Field(gt=0)
