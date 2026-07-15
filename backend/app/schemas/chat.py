"""Chat / conversation request/response schemas."""

from typing import Optional, List

from pydantic import BaseModel, Field


# ── Citation ──


class Citation(BaseModel):
    """A source reference attached to an assistant message."""

    material_id: int
    title: str
    chunk_index: int
    text: str
    page_number: Optional[int] = None
    source_number: Optional[int] = None
    citation_id: Optional[str] = None
    preview_url: Optional[str] = None


# ── Request ──


class ChatRequest(BaseModel):
    """Request body for sending a question."""

    question: str = Field(..., min_length=1, max_length=5000, description="用户问题")
    conversation_id: Optional[int] = Field(None, description="继续已有对话时传入")


# ── Response ──


class ChatResponse(BaseModel):
    """Response after AI generates an answer."""

    answer: str
    citations: List[Citation] = []
    conversation_id: int
    message_id: int


class ConversationListItem(BaseModel):
    """Summary item in conversation history list."""

    id: int
    title: str
    message_count: int = 0
    created_at: str
    updated_at: str


class MessageItem(BaseModel):
    """A single message in a conversation."""

    id: int
    role: str  # user | assistant
    content: str
    citations: Optional[List[Citation]] = None
    token_count: int
    created_at: str
