"""User-related Pydantic schemas."""

from pydantic import BaseModel, Field
from typing import Optional, List


class UserUpdate(BaseModel):
    """Partial update for current user. Only provided fields are changed."""

    username: Optional[str] = Field(
        None,
        min_length=3,
        max_length=64,
        pattern=r"^[a-zA-Z0-9_一-鿿]+$",
    )
    avatar_url: Optional[str] = None


class TodayTaskItem(BaseModel):
    """A single task shown in the dashboard's today_tasks list."""

    id: int
    title: str
    course_name: str
    priority: str
    due_date: Optional[str] = None
