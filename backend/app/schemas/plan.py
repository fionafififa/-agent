"""Study plan request schemas."""

from typing import Optional

from pydantic import BaseModel, Field


class PlanCreate(BaseModel):
    """Request body for generating a study plan."""

    goal: str = Field(..., min_length=1, max_length=5000)
    deadline: Optional[str] = Field(None, max_length=30)
    daily_hours: float = Field(2, gt=0, le=24)
    course_priority: str = Field("medium", pattern=r"^(low|medium|high|urgent)$")


class PhaseUpdate(BaseModel):
    """Update a plan phase completion status."""

    is_completed: bool


class PlanStatusUpdate(BaseModel):
    """Optional plan-level status update."""

    status: Optional[str] = Field(None, pattern=r"^(active|completed|archived)$")
