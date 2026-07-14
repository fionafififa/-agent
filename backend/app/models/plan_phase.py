from sqlalchemy import String, Integer, Text, Float, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base
from typing import Optional


class PlanPhase(Base):
    __tablename__ = "plan_phases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    plan_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("study_plans.id", ondelete="CASCADE"), nullable=False
    )
    phase_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, default=None)
    start_date: Mapped[Optional[str]] = mapped_column(String(30), default=None)
    end_date: Mapped[Optional[str]] = mapped_column(String(30), default=None)
    estimated_hours: Mapped[float] = mapped_column(Float, default=0.0)
    is_completed: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[str] = mapped_column(String(30), default="")

    # Relationships
    plan: Mapped["StudyPlan"] = relationship("StudyPlan", back_populates="phases")
