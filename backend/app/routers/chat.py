"""Chat and conversation history routes."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.middleware.auth import get_current_user
from app.models.user import User
from app.schemas.chat import ChatRequest
from app.schemas.common import paginated_response, success_response
from app.services.chat_service import ChatService

router = APIRouter(prefix="/courses/{course_id}/chat", tags=["对话"])


@router.post("")
async def send_message(
    course_id: int,
    req: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Send a question and get an AI-generated answer with source citations."""
    result = await ChatService(db).send_message(
        course_id=course_id,
        user_id=current_user.id,
        question=req.question,
        conversation_id=req.conversation_id,
    )
    return success_response(result, "回答生成成功")


@router.get("")
async def list_conversations(
    course_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List conversation history for a course."""
    items, total = await ChatService(db).list_conversations(
        course_id, current_user.id, page, page_size
    )
    return paginated_response(items, total, page, page_size)


@router.get("/{conversation_id}")
async def get_conversation_messages(
    course_id: int,
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get all messages in a course conversation."""
    items = await ChatService(db).get_messages(
        conversation_id, current_user.id, course_id
    )
    return success_response(items)


@router.delete("/{conversation_id}")
async def delete_conversation(
    course_id: int,
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a course conversation and all its messages."""
    await ChatService(db).delete_conversation(
        conversation_id, current_user.id, course_id
    )
    return success_response(None, "对话已删除")