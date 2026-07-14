"""Study plan request schemas."""

from typing import Optional

from pydantic import BaseModel, Field


class PlanCreate(BaseModel):
    """Request body for generating a study plan."""

    goal: str = Field(..., min_length=1, max_length=5000)
    deadline: str = Field(..., min_length=4, max_length=30)
    daily_hours: float = Field(..., gt=0, le=24)


class PhaseUpdate(BaseModel):
    """Update a plan phase completion status."""

    is_completed: bool


class PlanStatusUpdate(BaseModel):
    """Optional plan-level status update."""

    status: Optional[str] = Field(None, pattern=r"^(active|completed|archived)$")