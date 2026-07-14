"""User profile and dashboard business logic."""

from datetime import date, datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.models.user import User
from app.models.course import Course
from app.models.material import Material
from app.models.conversation import Conversation
from app.models.study_plan import StudyPlan
from app.models.task import Task
from app.schemas.user import UserUpdate
from app.utils.exceptions import NotFoundException, ConflictException
from app.core.error_codes import ErrorCode


class UserService:
    """User profile reads, updates, and dashboard aggregation."""

    def __init__(self, db: AsyncSession):
        self.db = db

    # ---- Public API ----

    async def get_profile(self, user_id: int) -> dict:
        """Return the current user's profile with course count."""
        user = await self._get_user_or_404(user_id)

        course_count = await self._count_where(
            Course, Course.user_id == user_id
        )

        return {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "avatar_url": user.avatar_url,
            "role": user.role,
            "course_count": course_count,
            "created_at": user.created_at,
        }

    async def update_profile(self, user_id: int, req: UserUpdate) -> dict:
        """Update username and/or avatar_url for the current user."""
        user = await self._get_user_or_404(user_id)

        if req.username is not None and req.username != user.username:
            # Ensure username is not taken
            conflict = await self.db.execute(
                select(User).where(
                    User.username == req.username, User.id != user_id
                )
            )
            if conflict.scalar_one_or_none():
                raise ConflictException(
                    ErrorCode.USER_001, "用户名已被占用"
                )
            user.username = req.username

        if req.avatar_url is not None:
            user.avatar_url = req.avatar_url

        user.updated_at = datetime.now(timezone.utc).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        await self.db.flush()

        return {
            "id": user.id,
            "username": user.username,
            "avatar_url": user.avatar_url,
        }

    async def get_dashboard(self, user_id: int) -> dict:
        """Aggregate dashboard statistics and today's pending tasks."""
        await self._get_user_or_404(user_id)  # 404 if user gone

        active_courses = await self._count_where(
            Course,
            Course.user_id == user_id,
            Course.status == "active",
        )
        total_materials = await self._count_where(
            Material, Material.user_id == user_id
        )
        total_conversations = await self._count_where(
            Conversation, Conversation.user_id == user_id
        )
        active_plans = await self._count_where(
            StudyPlan,
            StudyPlan.user_id == user_id,
            StudyPlan.status == "active",
        )
        pending_tasks = await self._count_where(
            Task,
            Task.user_id == user_id,
            Task.status.in_(["todo", "in_progress"]),
        )

        # Today's tasks — join with course to show course_name
        today_str = date.today().isoformat()
        result = await self.db.execute(
            select(Task, Course.name)
            .join(Course, Task.course_id == Course.id)
            .where(
                Task.user_id == user_id,
                Task.due_date == today_str,
                Task.status.in_(["todo", "in_progress"]),
            )
            .order_by(Task.priority)
            .limit(10)
        )
        today_tasks = [
            {
                "id": task.id,
                "title": task.title,
                "course_name": course_name,
                "priority": task.priority,
                "due_date": task.due_date,
            }
            for task, course_name in result.all()
        ]

        return {
            "active_courses": active_courses,
            "total_materials": total_materials,
            "total_conversations": total_conversations,
            "active_plans": active_plans,
            "pending_tasks": pending_tasks,
            "today_tasks": today_tasks,
        }

    # ---- Private helpers ----

    async def _get_user_or_404(self, user_id: int) -> User:
        result = await self.db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if not user:
            raise NotFoundException(ErrorCode.USER_002, "用户不存在")
        return user

    async def _count_where(self, model, *conditions) -> int:
        result = await self.db.execute(
            select(func.count(model.id)).where(*conditions)
        )
        return result.scalar() or 0
