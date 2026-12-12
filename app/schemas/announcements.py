from datetime import datetime

from pydantic import BaseModel, Field, ConfigDict


class AnnouncementCreate(BaseModel):
    title: str = Field(min_length=4, max_length=180)
    body: str = Field(min_length=5, max_length=4000)
    course_id: int | None = None
    priority: str = Field(default="NORMAL", pattern="^(NORMAL|IMPORTANT)$")


class AnnouncementUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=4, max_length=180)
    body: str | None = Field(default=None, min_length=5, max_length=4000)
    course_id: int | None = None
    priority: str | None = Field(default=None, pattern="^(NORMAL|IMPORTANT)$")


class AnnouncementResponse(BaseModel):
    id: int
    title: str
    body: str
    course_id: int | None
    course_name: str | None
    priority: str
    author_name: str
    published_at: datetime

    model_config = ConfigDict(from_attributes=True)
