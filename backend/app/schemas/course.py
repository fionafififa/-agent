"""Course-related Pydantic schemas."""

from pydantic import BaseModel, Field
from typing import Optional


class CourseCreate(BaseModel):
    """Create a new course. The creating user becomes the owner."""

    name: str = Field(..., min_length=1, max_length=256)
    description: Optional[str] = None
    teacher: Optional[str] = Field(None, max_length=128)
    semester: Optional[str] = Field(None, max_length=50)


class CourseUpdate(BaseModel):
    """Partial update for a course. Only provided fields are changed."""

    name: Optional[str] = Field(None, min_length=1, max_length=256)
    description: Optional[str] = None
    teacher: Optional[str] = Field(None, max_length=128)
    semester: Optional[str] = Field(None, max_length=50)
    status: Optional[str] = Field(None, pattern=r"^(active|archived)$")
