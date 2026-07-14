from sqlalchemy import String, Integer, Text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base
from typing import Optional, List


class Material(Base):
    __tablename__ = "materials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    course_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    material_type: Mapped[str] = mapped_column(String(50), default="other")
    file_path: Mapped[Optional[str]] = mapped_column(Text, default=None)
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    file_format: Mapped[Optional[str]] = mapped_column(String(20), default=None)
    raw_text: Mapped[Optional[str]] = mapped_column(Text, default=None)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    is_vectorized: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[str] = mapped_column(String(30), default="")
    updated_at: Mapped[str] = mapped_column(String(30), default="")

    # Relationships
    course: Mapped["Course"] = relationship("Course", back_populates="materials")
    chunks: Mapped[List["MaterialChunk"]] = relationship(
        "MaterialChunk", back_populates="material", lazy="selectin", cascade="all, delete-orphan"
    )
