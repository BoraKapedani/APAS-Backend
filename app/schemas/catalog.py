from pydantic import BaseModel


class CourseCatalogItem(BaseModel):
    id: int
    program_id: int
    code: str
    name: str
    credits: int
    semester_number: int


class SemesterCatalogItem(BaseModel):
    id: int
    academic_year_id: int
    academic_year: str
    number: int
    is_current: bool
