"""Task routes."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.middleware.auth import get_current_user
from app.models.user import User
from app.schemas.common import paginated_response, success_response
from app.schemas.task import TaskBatchCreate, TaskCreate, TaskUpdate
from app.services.task_service import TaskService

router = APIRouter(prefix="/courses/{course_id}/tasks", tags=["任务"])


@router.post("", status_code=201)
async def create_task(
    course_id: int,
    req: TaskCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a task for the current course."""
    result = await TaskService(db).create(current_user.id, course_id, req)
    return success_response(result, "任务创建成功", 201)


@router.get("")
async def list_tasks(
    course_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[str] = Query(None, pattern=r"^(todo|in_progress|done)$"),
    priority: Optional[str] = Query(None, pattern=r"^(low|medium|high|urgent)$"),
    due_before: Optional[str] = Query(None, max_length=30),
    plan_id: Optional[int] = Query(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List tasks for the current course."""
    items, total = await TaskService(db).list_tasks(
        current_user.id,
        course_id,
        page,
        page_size,
        status=status,
        priority=priority,
        due_before=due_before,
        plan_id=plan_id,
    )
    return paginated_response(items, total, page, page_size)


@router.patch("/{task_id}")
async def update_task(
    course_id: int,
    task_id: int,
    req: TaskUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update a task."""
    result = await TaskService(db).update(current_user.id, course_id, task_id, req)
    return success_response(result, "任务已更新")


@router.delete("/{task_id}")
async def delete_task(
    course_id: int,
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a task."""
    await TaskService(db).delete(current_user.id, course_id, task_id)
    return success_response(None, "任务已删除")


@router.post("/batch", status_code=201)
async def batch_create_tasks(
    course_id: int,
    req: TaskBatchCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create several tasks for the current course."""
    tasks = await TaskService(db).batch_create(current_user.id, course_id, req.tasks)
    return success_response({"tasks": tasks}, f"已创建 {len(tasks)} 个任务", 201)
