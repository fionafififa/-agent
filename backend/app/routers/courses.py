"""Course CRUD routes — all require authentication."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.middleware.auth import get_current_user
from app.models.user import User
from app.schemas.course import CourseCreate, CourseUpdate
from app.schemas.common import success_response, paginated_response
from app.services.course_service import CourseService

router = APIRouter(prefix="/courses", tags=["课程"])


@router.post("", status_code=201)
async def create_course(
    req: CourseCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new course. The authenticated user becomes the owner."""
    result = await CourseService(db).create(current_user.id, req)
    return success_response(result, "课程创建成功", 201)


@router.get("")
async def list_courses(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[str] = Query(None, pattern=r"^(active|archived)$"),
    search: Optional[str] = Query(None, max_length=256),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List current user's courses with optional status/search filters."""
    items, total = await CourseService(db).list_courses(
        current_user.id, page, page_size, status, search
    )
    return paginated_response(items, total, page, page_size)


@router.get("/{course_id}")
async def get_course(
    course_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get course detail with material, conversation, plan, and task counts."""
    result = await CourseService(db).get_detail(current_user.id, course_id)
    return success_response(result)


@router.patch("/{course_id}")
async def update_course(
    course_id: int,
    req: CourseUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update course fields. Returns 403 if not the owner."""
    result = await CourseService(db).update(
        current_user.id, course_id, req
    )
    return success_response(result, "更新成功")


@router.delete("/{course_id}")
async def delete_course(
    course_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a course and all associated data (cascade)."""
    await CourseService(db).delete(current_user.id, course_id)
    return success_response(None, "课程已删除")
