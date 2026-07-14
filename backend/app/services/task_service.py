"""Task CRUD business logic."""

from datetime import datetime, timezone
from typing import List, Optional, Tuple

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.error_codes import ErrorCode
from app.models.course import Course
from app.models.task import Task
from app.schemas.task import TaskCreate, TaskUpdate
from app.utils.exceptions import ForbiddenException, NotFoundException


class TaskService:
    """Handles course-scoped task CRUD with ownership checks."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, user_id: int, course_id: int, req: TaskCreate) -> dict:
        """Create one task under a course owned by the current user."""
        await self._ensure_course_owner(user_id, course_id)
        task = self._build_task(user_id, course_id, req)
        self.db.add(task)
        await self.db.flush()
        await self.db.refresh(task)
        return self._serialize(task)

    async def batch_create(
        self, user_id: int, course_id: int, requests: List[TaskCreate]
    ) -> List[dict]:
        """Create multiple tasks for generated plans or bulk entry."""
        await self._ensure_course_owner(user_id, course_id)
        tasks = [self._build_task(user_id, course_id, req) for req in requests]
        self.db.add_all(tasks)
        await self.db.flush()
        for task in tasks:
            await self.db.refresh(task)
        return [self._serialize(task) for task in tasks]

    async def list_tasks(
        self,
        user_id: int,
        course_id: int,
        page: int,
        page_size: int,
        status: Optional[str] = None,
        priority: Optional[str] = None,
        due_before: Optional[str] = None,
        plan_id: Optional[int] = None,
    ) -> Tuple[List[dict], int]:
        """Return paginated tasks for one course."""
        await self._ensure_course_owner(user_id, course_id)
        conditions = [Task.user_id == user_id, Task.course_id == course_id]

        if status:
            conditions.append(Task.status == status)
        if priority:
            conditions.append(Task.priority == priority)
        if due_before:
            conditions.append(Task.due_date <= due_before)
        if plan_id is not None:
            conditions.append(Task.plan_id == plan_id)

        total = (
            await self.db.execute(select(func.count(Task.id)).where(*conditions))
        ).scalar() or 0

        result = await self.db.execute(
            select(Task)
            .where(*conditions)
            .order_by(Task.status, Task.due_date.is_(None), Task.due_date, Task.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return [self._serialize(task) for task in result.scalars().all()], total

    async def update(
        self, user_id: int, course_id: int, task_id: int, req: TaskUpdate
    ) -> dict:
        """Patch a task owned by the current user."""
        await self._ensure_course_owner(user_id, course_id)
        task = await self._get_task_or_404(user_id, course_id, task_id)
        update_data = req.model_dump(exclude_unset=True)
        if update_data:
            for field, value in update_data.items():
                setattr(task, field, value)
            task.updated_at = self._now()
            await self.db.flush()
            await self.db.refresh(task)
        return self._serialize(task)

    async def delete(self, user_id: int, course_id: int, task_id: int) -> None:
        """Delete a task owned by the current user."""
        await self._ensure_course_owner(user_id, course_id)
        task = await self._get_task_or_404(user_id, course_id, task_id)
        await self.db.delete(task)
        await self.db.flush()

    def _build_task(self, user_id: int, course_id: int, req: TaskCreate) -> Task:
        now = self._now()
        data = req.model_dump()
        return Task(
            user_id=user_id,
            course_id=course_id,
            title=data["title"],
            description=data.get("description"),
            priority=data.get("priority") or "medium",
            due_date=data.get("due_date"),
            estimated_minutes=data.get("estimated_minutes") or 0,
            status=data.get("status") or "todo",
            plan_id=data.get("plan_id"),
            phase_id=data.get("phase_id"),
            is_ai_generated=data.get("is_ai_generated") or 0,
            created_at=now,
            updated_at=now,
        )

    async def _ensure_course_owner(self, user_id: int, course_id: int) -> Course:
        result = await self.db.execute(select(Course).where(Course.id == course_id))
        course = result.scalar_one_or_none()
        if not course:
            raise NotFoundException(ErrorCode.COURSE_001, "课程不存在")
        if course.user_id != user_id:
            raise ForbiddenException(ErrorCode.COURSE_002, "只能操作自己的课程")
        return course

    async def _get_task_or_404(self, user_id: int, course_id: int, task_id: int) -> Task:
        result = await self.db.execute(
            select(Task).where(
                Task.id == task_id,
                Task.user_id == user_id,
                Task.course_id == course_id,
            )
        )
        task = result.scalar_one_or_none()
        if not task:
            raise NotFoundException(ErrorCode.TASK_001, "任务不存在")
        return task

    @staticmethod
    def _serialize(task: Task) -> dict:
        return {
            "id": task.id,
            "course_id": task.course_id,
            "plan_id": task.plan_id,
            "phase_id": task.phase_id,
            "title": task.title,
            "description": task.description,
            "priority": task.priority,
            "due_date": task.due_date,
            "estimated_minutes": task.estimated_minutes,
            "status": task.status,
            "is_ai_generated": task.is_ai_generated,
            "created_at": task.created_at,
            "updated_at": task.updated_at,
        }

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
