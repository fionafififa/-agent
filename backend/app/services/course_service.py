"""Course CRUD business logic with ownership checks."""

from datetime import datetime, timezone
from typing import Optional, Tuple, List

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.models.course import Course
from app.models.material import Material
from app.models.conversation import Conversation
from app.models.study_plan import StudyPlan
from app.models.task import Task
from app.schemas.course import CourseCreate, CourseUpdate
from app.utils.exceptions import NotFoundException, ForbiddenException
from app.core.error_codes import ErrorCode


class CourseService:
    """Handles all course operations: create, list, read, update, delete.

    Every operation validates that the requesting user owns the course
    (except creation, where ownership is assigned).
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    # ---- Public API ----

    async def create(self, user_id: int, req: CourseCreate) -> dict:
        """Create a new course owned by `user_id`."""
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        course = Course(
            user_id=user_id,
            name=req.name,
            description=req.description,
            teacher=req.teacher,
            semester=req.semester,
            status="active",
            created_at=now,
            updated_at=now,
        )
        self.db.add(course)
        await self.db.flush()
        await self.db.refresh(course)

        return {
            "id": course.id,
            "name": course.name,
            "description": course.description,
            "teacher": course.teacher,
            "semester": course.semester,
            "status": course.status,
            "created_at": course.created_at,
        }

    async def list_courses(
        self,
        user_id: int,
        page: int,
        page_size: int,
        status: Optional[str],
        search: Optional[str],
    ) -> Tuple[List[dict], int]:
        """Paginated course list for a user with optional filters."""
        conditions = [Course.user_id == user_id]

        if status:
            conditions.append(Course.status == status)
        if search:
            conditions.append(Course.name.contains(search))

        base_query = select(Course).where(*conditions)
        count_query = select(func.count(Course.id)).where(*conditions)

        total = (await self.db.execute(count_query)).scalar() or 0

        result = await self.db.execute(
            base_query.order_by(Course.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        courses = result.scalars().all()

        # For MVP (max 20 items/page), per-course count queries are
        # acceptable. Future: replace with a single GROUP BY subquery.
        items = []
        for course in courses:
            mat_count = await self._count_where(
                Material, Material.course_id == course.id
            )
            items.append({
                "id": course.id,
                "name": course.name,
                "description": course.description,
                "teacher": course.teacher,
                "semester": course.semester,
                "status": course.status,
                "material_count": mat_count,
                "created_at": course.created_at,
            })

        return items, total

    async def get_detail(self, user_id: int, course_id: int) -> dict:
        """Course detail with four aggregate counts."""
        course = await self._get_course_or_404(course_id)
        self._check_ownership(user_id, course)

        mat_count = await self._count_where(
            Material, Material.course_id == course_id
        )
        conv_count = await self._count_where(
            Conversation, Conversation.course_id == course_id
        )
        plan_count = await self._count_where(
            StudyPlan, StudyPlan.course_id == course_id
        )
        task_count = await self._count_where(
            Task, Task.course_id == course_id
        )

        return {
            "id": course.id,
            "name": course.name,
            "description": course.description,
            "teacher": course.teacher,
            "semester": course.semester,
            "status": course.status,
            "material_count": mat_count,
            "conversation_count": conv_count,
            "plan_count": plan_count,
            "task_count": task_count,
            "created_at": course.created_at,
            "updated_at": course.updated_at,
        }

    async def update(
        self, user_id: int, course_id: int, req: CourseUpdate
    ) -> dict:
        """Update course fields. Returns full detail after update."""
        course = await self._get_course_or_404(course_id)
        self._check_ownership(user_id, course)

        update_data = req.model_dump(exclude_unset=True)
        if not update_data:
            return await self.get_detail(user_id, course_id)

        for field, value in update_data.items():
            setattr(course, field, value)

        course.updated_at = datetime.now(timezone.utc).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        await self.db.flush()
        await self.db.refresh(course)

        return await self.get_detail(user_id, course_id)

    async def delete(self, user_id: int, course_id: int) -> None:
        """Delete a course. CASCADE handles materials, conversations,
        plans, and tasks automatically."""
        course = await self._get_course_or_404(course_id)
        self._check_ownership(user_id, course)

        await self.db.delete(course)
        await self.db.flush()

    # ---- Private helpers ----

    async def _get_course_or_404(self, course_id: int) -> Course:
        result = await self.db.execute(
            select(Course).where(Course.id == course_id)
        )
        course = result.scalar_one_or_none()
        if not course:
            raise NotFoundException(ErrorCode.COURSE_001, "课程不存在")
        return course

    @staticmethod
    def _check_ownership(user_id: int, course: Course) -> None:
        if course.user_id != user_id:
            raise ForbiddenException(
                ErrorCode.COURSE_002, "只能操作自己的课程"
            )

    async def _count_where(self, model, *conditions) -> int:
        result = await self.db.execute(
            select(func.count(model.id)).where(*conditions)
        )
        return result.scalar() or 0
