"""Task request and response schemas."""

from typing import List, Optional

from pydantic import BaseModel, Field


STATUS_PATTERN = r"^(todo|in_progress|done)$"
PRIORITY_PATTERN = r"^(low|medium|high|urgent)$"


class TaskCreate(BaseModel):
    """Create a course task."""

    title: str = Field(..., min_length=1, max_length=256)
    description: Optional[str] = None
    priority: str = Field("medium", pattern=PRIORITY_PATTERN)
    due_date: Optional[str] = Field(None, max_length=30)
    estimated_minutes: int = Field(0, ge=0)
    status: str = Field("todo", pattern=STATUS_PATTERN)
    plan_id: Optional[int] = None
    phase_id: Optional[int] = None
    is_ai_generated: int = Field(0, ge=0, le=1)


class TaskUpdate(BaseModel):
    """Partial update for a task."""

    title: Optional[str] = Field(None, min_length=1, max_length=256)
    description: Optional[str] = None
    priority: Optional[str] = Field(None, pattern=PRIORITY_PATTERN)
    due_date: Optional[str] = Field(None, max_length=30)
    estimated_minutes: Optional[int] = Field(None, ge=0)
    status: Optional[str] = Field(None, pattern=STATUS_PATTERN)
    plan_id: Optional[int] = None
    phase_id: Optional[int] = None
    is_ai_generated: Optional[int] = Field(None, ge=0, le=1)


class TaskBatchCreate(BaseModel):
    """Create several tasks in one request."""

    tasks: List[TaskCreate] = Field(..., min_length=1, max_length=100)
