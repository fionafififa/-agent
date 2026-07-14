"""Study plan generation and CRUD business logic."""

from datetime import date, datetime, timedelta, timezone
from math import ceil
from typing import List, Tuple

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.error_codes import ErrorCode
from app.models.course import Course
from app.models.material import Material
from app.models.plan_phase import PlanPhase
from app.models.study_plan import StudyPlan
from app.models.task import Task
from app.schemas.plan import PhaseUpdate, PlanCreate
from app.utils.exceptions import ForbiddenException, NotFoundException


class PlanService:
    """Course-scoped study plan generation and phase progress tracking."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, user_id: int, course_id: int, req: PlanCreate) -> dict:
        """Create a deterministic MVP study plan with phases and phase tasks."""
        course = await self._ensure_course_owner(user_id, course_id)
        now = self._now()
        deadline = self._parse_deadline(req.deadline)
        today = date.today()
        days = max((deadline - today).days + 1, 1)
        phase_count = self._phase_count(days)

        plan = StudyPlan(
            user_id=user_id,
            course_id=course_id,
            goal=req.goal,
            deadline=deadline.isoformat(),
            daily_hours=req.daily_hours,
            total_phases=phase_count,
            status="active",
            created_at=now,
            updated_at=now,
        )
        self.db.add(plan)
        await self.db.flush()
        await self.db.refresh(plan)

        material_titles = await self._material_titles(course_id)
        phase_specs = self._generate_phase_specs(
            course=course,
            goal=req.goal,
            today=today,
            deadline=deadline,
            daily_hours=req.daily_hours,
            phase_count=phase_count,
            material_titles=material_titles,
        )

        phases: List[PlanPhase] = []
        for spec in phase_specs:
            phase = PlanPhase(
                plan_id=plan.id,
                phase_number=spec["phase_number"],
                title=spec["title"],
                description=spec["description"],
                start_date=spec["start_date"],
                end_date=spec["end_date"],
                estimated_hours=spec["estimated_hours"],
                is_completed=0,
                created_at=now,
            )
            self.db.add(phase)
            phases.append(phase)

        await self.db.flush()
        for phase in phases:
            await self.db.refresh(phase)

        for phase in phases:
            task = Task(
                user_id=user_id,
                course_id=course_id,
                plan_id=plan.id,
                phase_id=phase.id,
                title=phase.title,
                description=phase.description,
                priority="medium" if phase.phase_number < phase_count else "high",
                due_date=phase.end_date,
                estimated_minutes=max(int(round(phase.estimated_hours * 60)), 30),
                status="todo",
                is_ai_generated=1,
                created_at=now,
                updated_at=now,
            )
            self.db.add(task)

        await self.db.flush()
        return await self.get_detail(user_id, course_id, plan.id)

    async def list_plans(
        self, user_id: int, course_id: int, page: int, page_size: int
    ) -> Tuple[List[dict], int]:
        """List plans for one course."""
        await self._ensure_course_owner(user_id, course_id)
        conditions = [StudyPlan.user_id == user_id, StudyPlan.course_id == course_id]
        total = (
            await self.db.execute(select(func.count(StudyPlan.id)).where(*conditions))
        ).scalar() or 0
        result = await self.db.execute(
            select(StudyPlan)
            .where(*conditions)
            .order_by(StudyPlan.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        plans = result.scalars().all()
        items = []
        for plan in plans:
            completed = await self._count_where(
                PlanPhase,
                PlanPhase.plan_id == plan.id,
                PlanPhase.is_completed == 1,
            )
            items.append({
                "id": plan.id,
                "goal": plan.goal,
                "deadline": plan.deadline,
                "daily_hours": plan.daily_hours,
                "total_phases": plan.total_phases,
                "completed_phases": completed,
                "status": plan.status,
                "created_at": plan.created_at,
                "updated_at": plan.updated_at,
            })
        return items, total

    async def get_detail(self, user_id: int, course_id: int, plan_id: int) -> dict:
        """Return plan detail including phases and linked tasks."""
        plan = await self._get_plan_or_404(user_id, course_id, plan_id)
        phases = await self._get_phases(plan_id)
        tasks = await self._get_plan_tasks(user_id, course_id, plan_id)
        completed = sum(1 for phase in phases if phase.is_completed)
        return {
            "id": plan.id,
            "course_id": plan.course_id,
            "goal": plan.goal,
            "deadline": plan.deadline,
            "daily_hours": plan.daily_hours,
            "total_phases": plan.total_phases,
            "completed_phases": completed,
            "status": plan.status,
            "phases": [self._serialize_phase(phase) for phase in phases],
            "tasks": [self._serialize_task(task) for task in tasks],
            "created_at": plan.created_at,
            "updated_at": plan.updated_at,
        }

    async def update_phase(
        self,
        user_id: int,
        course_id: int,
        plan_id: int,
        phase_id: int,
        req: PhaseUpdate,
    ) -> dict:
        """Toggle a phase completion state and keep plan status in sync."""
        plan = await self._get_plan_or_404(user_id, course_id, plan_id)
        result = await self.db.execute(
            select(PlanPhase).where(
                PlanPhase.id == phase_id,
                PlanPhase.plan_id == plan_id,
            )
        )
        phase = result.scalar_one_or_none()
        if not phase:
            raise NotFoundException(ErrorCode.PLAN_001, "计划阶段不存在")

        phase.is_completed = 1 if req.is_completed else 0
        plan.updated_at = self._now()
        phases = await self._get_phases(plan_id)
        completed_count = sum(
            1 if item.id == phase.id else int(item.is_completed) for item in phases
        )
        plan.status = "completed" if completed_count == len(phases) and phases else "active"
        await self.db.flush()
        await self.db.refresh(phase)
        return self._serialize_phase(phase)

    async def archive(self, user_id: int, course_id: int, plan_id: int) -> dict:
        plan = await self._get_plan_or_404(user_id, course_id, plan_id)
        plan.status = "archived"
        plan.updated_at = self._now()
        await self.db.flush()
        return await self.get_detail(user_id, course_id, plan_id)

    async def _ensure_course_owner(self, user_id: int, course_id: int) -> Course:
        result = await self.db.execute(select(Course).where(Course.id == course_id))
        course = result.scalar_one_or_none()
        if not course:
            raise NotFoundException(ErrorCode.COURSE_001, "课程不存在")
        if course.user_id != user_id:
            raise ForbiddenException(ErrorCode.COURSE_002, "只能操作自己的课程")
        return course

    async def _get_plan_or_404(self, user_id: int, course_id: int, plan_id: int) -> StudyPlan:
        await self._ensure_course_owner(user_id, course_id)
        result = await self.db.execute(
            select(StudyPlan).where(
                StudyPlan.id == plan_id,
                StudyPlan.user_id == user_id,
                StudyPlan.course_id == course_id,
            )
        )
        plan = result.scalar_one_or_none()
        if not plan:
            raise NotFoundException(ErrorCode.PLAN_001, "学习计划不存在")
        return plan

    async def _get_phases(self, plan_id: int) -> List[PlanPhase]:
        result = await self.db.execute(
            select(PlanPhase)
            .where(PlanPhase.plan_id == plan_id)
            .order_by(PlanPhase.phase_number)
        )
        return result.scalars().all()

    async def _get_plan_tasks(self, user_id: int, course_id: int, plan_id: int) -> List[Task]:
        result = await self.db.execute(
            select(Task)
            .where(Task.user_id == user_id, Task.course_id == course_id, Task.plan_id == plan_id)
            .order_by(Task.due_date.is_(None), Task.due_date, Task.id)
        )
        return result.scalars().all()

    async def _material_titles(self, course_id: int) -> List[str]:
        result = await self.db.execute(
            select(Material.title)
            .where(Material.course_id == course_id)
            .order_by(Material.created_at.desc())
            .limit(6)
        )
        return [title for title in result.scalars().all() if title]

    async def _count_where(self, model, *conditions) -> int:
        result = await self.db.execute(select(func.count(model.id)).where(*conditions))
        return result.scalar() or 0

    def _generate_phase_specs(
        self,
        course: Course,
        goal: str,
        today: date,
        deadline: date,
        daily_hours: float,
        phase_count: int,
        material_titles: List[str],
    ) -> List[dict]:
        total_days = max((deadline - today).days + 1, 1)
        days_per_phase = max(ceil(total_days / phase_count), 1)
        material_hint = "、".join(material_titles[:3]) if material_titles else "课程资料、课堂讲义和练习题"
        templates = [
            ("资料整理与目标拆解", "梳理{materials}，明确本轮学习目标、重点范围和已有薄弱点。"),
            ("重点理解与知识建构", "围绕目标“{goal}”复习核心概念，结合资料片段建立知识框架。"),
            ("练习巩固与错题回看", "安排题目练习、错题复盘和关键步骤总结，确认高频问题已经掌握。"),
            ("输出检查与考前收尾", "用自测、提问和摘要输出检查掌握情况，整理最后需要回看的资料。"),
        ]

        specs = []
        for index in range(phase_count):
            start = today + timedelta(days=index * days_per_phase)
            end = min(deadline, start + timedelta(days=days_per_phase - 1))
            label, description_template = templates[min(index, len(templates) - 1)]
            estimated_hours = round(max(((end - start).days + 1) * daily_hours, daily_hours), 1)
            specs.append({
                "phase_number": index + 1,
                "title": f"第 {index + 1} 阶段：{label}",
                "description": description_template.format(
                    materials=material_hint,
                    goal=goal,
                    course=course.name,
                ),
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
                "estimated_hours": estimated_hours,
            })
        return specs

    @staticmethod
    def _phase_count(days: int) -> int:
        if days <= 3:
            return 1
        if days <= 7:
            return 2
        if days <= 14:
            return 3
        return 4

    @staticmethod
    def _parse_deadline(value: str) -> date:
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            raise NotFoundException(ErrorCode.PLAN_002, "截止日期格式应为 yyyy-mm-dd")

    @staticmethod
    def _serialize_phase(phase: PlanPhase) -> dict:
        return {
            "id": phase.id,
            "phase_number": phase.phase_number,
            "title": phase.title,
            "description": phase.description,
            "start_date": phase.start_date,
            "end_date": phase.end_date,
            "estimated_hours": phase.estimated_hours,
            "is_completed": bool(phase.is_completed),
            "created_at": phase.created_at,
        }

    @staticmethod
    def _serialize_task(task: Task) -> dict:
        return {
            "id": task.id,
            "title": task.title,
            "status": task.status,
            "priority": task.priority,
            "due_date": task.due_date,
            "estimated_minutes": task.estimated_minutes,
            "phase_id": task.phase_id,
        }

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")