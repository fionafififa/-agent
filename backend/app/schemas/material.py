"""Material (course resource) request/response schemas."""

from typing import Optional, List

from pydantic import BaseModel, Field


# ── Chunk ──


class ChunkItem(BaseModel):
    """A single text chunk within a material."""

    id: int
    chunk_index: int
    chunk_text: str
    token_count: int
    vector_id: Optional[str] = None
    page_number: Optional[int] = None


# ── Response ──


class MaterialItem(BaseModel):
    """Summary item shown in material list."""

    id: int
    course_id: int
    title: str
    material_type: str
    file_format: Optional[str] = None
    file_size: int
    chunk_count: int
    is_vectorized: int  # 0 or 1
    created_at: str


class MaterialDetail(BaseModel):
    """Full material detail including its chunks."""

    id: int
    course_id: int
    title: str
    material_type: str
    file_format: Optional[str] = None
    file_path: Optional[str] = None
    file_size: int
    raw_text: Optional[str] = None
    chunk_count: int
    is_vectorized: int
    chunks: List[ChunkItem] = []
    created_at: str
    updated_at: str


class MaterialVectorizeResult(BaseModel):
    """Returned after triggering vectorization."""

    material_id: int
    chunk_count: int
    is_vectorized: int
