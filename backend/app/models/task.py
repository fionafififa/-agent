from sqlalchemy import String, Integer, Text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base
from typing import Optional


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    course_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False
    )
    plan_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("study_plans.id", ondelete="SET NULL"), default=None
    )
    phase_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("plan_phases.id", ondelete="SET NULL"), default=None
    )
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, default=None)
    priority: Mapped[str] = mapped_column(String(20), default="medium")
    due_date: Mapped[Optional[str]] = mapped_column(String(30), default=None)
    estimated_minutes: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="todo")
    is_ai_generated: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[str] = mapped_column(String(30), default="")
    updated_at: Mapped[str] = mapped_column(String(30), default="")

    # Relationships
    course: Mapped["Course"] = relationship("Course", back_populates="tasks")
