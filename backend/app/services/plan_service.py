"""Study plan generation and CRUD business logic."""

from datetime import date, datetime, timedelta, timezone
import json
import re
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
from app.utils.exceptions import AppException, ForbiddenException, NotFoundException
from app.utils.llm_client import get_llm_client


class PlanService:
    """Course-scoped study plan generation and phase progress tracking."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, user_id: int, course_id: int, req: PlanCreate) -> dict:
        """Create a goal-aware study plan and executable tasks with the LLM."""
        course = await self._ensure_course_owner(user_id, course_id)
        now = self._now()
        today = date.today()
        material_titles = await self._material_titles(course_id)
        generated = await self._generate_with_llm(course, req, today, material_titles)
        deadline = self._parse_deadline(generated["deadline"])
        phase_specs = generated["phases"]
        task_specs = generated["tasks"]
        phase_count = len(phase_specs)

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

        for spec in task_specs:
            phase_index = min(max(int(spec.get("phase_number", 1)) - 1, 0), len(phases) - 1)
            phase = phases[phase_index]
            task = Task(
                user_id=user_id,
                course_id=course_id,
                plan_id=plan.id,
                phase_id=phase.id,
                title=str(spec["title"])[:256],
                description=str(spec.get("description") or "") or None,
                priority=spec.get("priority", req.course_priority),
                due_date=spec["due_date"],
                estimated_minutes=max(int(spec.get("estimated_minutes", 30)), 15),
                status="todo",
                is_ai_generated=1,
                created_at=now,
                updated_at=now,
            )
            self.db.add(task)

        await self.db.flush()
        detail = await self.get_detail(user_id, course_id, plan.id)
        detail["deadline_was_defaulted"] = generated.get("deadline_source") == "default"
        detail["generation_note"] = generated.get("note", "")
        return detail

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

    async def _generate_with_llm(
        self, course: Course, req: PlanCreate, today: date, material_titles: List[str]
    ) -> dict:
        default_deadline = today + timedelta(days=7)
        requested_deadline = req.deadline or "未单独填写；请先从目标原话识别日期，确实没有则使用默认日期"
        materials = "、".join(material_titles) if material_titles else "暂无已上传资料"
        prompt = f"""你是一位学习规划师。请针对一门课程生成真正可执行、与目标内容相关的学习计划。
今天：{today.isoformat()}
课程：{course.name}
课程优先级：{req.course_priority}
用户原话：{req.goal}
单独填写的截止日期：{requested_deadline}
无任何日期时的默认截止日期：{default_deadline.isoformat()}
表单中的默认每日可用时间：{req.daily_hours} 小时
可用课程资料：{materials}

只规划“{course.name}”这一门课程。先从用户原话中提取专门针对这门课程的目标、日期和每日时长；例如“每天学习30分钟操作系统”对操作系统应使用每天30分钟，并覆盖表单默认时间。其他课程的要求只能用于理解整体节奏，不能生成到本课程任务里。理解绝对或相对日期（如“月底”“两周内”“下周五”）；单独填写日期优先。不要机械套用固定三阶段，按目标和时间跨度生成 2-5 个阶段、3-12 个具体任务。高优先级课程应更早安排、更高频，任务标题必须写清要学的内容或产出，不能只写“阶段一”。日期必须在今天至截止日内。
只返回 JSON，不要 Markdown：
{{"deadline":"YYYY-MM-DD","deadline_source":"input|goal|default","note":"一句个性化安排说明","phases":[{{"phase_number":1,"title":"阶段名","description":"本阶段成果","start_date":"YYYY-MM-DD","end_date":"YYYY-MM-DD","estimated_hours":2}}],"tasks":[{{"phase_number":1,"title":"具体任务","description":"完成标准","priority":"low|medium|high|urgent","due_date":"YYYY-MM-DD","estimated_minutes":60}}]}}"""
        messages = [
            {"role": "system", "content": "你是学习计划 JSON 生成器，只输出一个严格、完整、可解析的 JSON 对象。所有字符串中的换行必须转义，禁止尾随逗号、注释和 Markdown。"},
            {"role": "user", "content": prompt},
        ]
        last_error = None
        for attempt in range(2):
            result = await get_llm_client().chat(
                messages,
                temperature=0.25 if attempt == 0 else 0,
                max_tokens=3500,
            )
            content = result.get("content", "")
            try:
                data = self._extract_json(content)
                return self._normalize_generated(data, today, default_deadline, req)
            except (AppException, TypeError, ValueError, KeyError) as exc:
                last_error = exc
                messages.extend([
                    {"role": "assistant", "content": content},
                    {"role": "user", "content": "上面的结果无法解析或字段不完整。请修正后重新输出完整 JSON；不要解释、不要省略任何字段、不要使用 Markdown。"},
                ])
        raise NotFoundException(ErrorCode.PLAN_002, f"{course.name}的 AI 计划生成失败，请重试") from last_error

    @staticmethod
    def _extract_json(content: str) -> dict:
        cleaned = re.sub(r"^```(?:json)?|```$", "", content.strip(), flags=re.IGNORECASE | re.MULTILINE).strip()
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if not match:
            raise NotFoundException(ErrorCode.PLAN_002, "大模型未返回有效计划，请重试")
        candidate = match.group(0)
        try:
            return json.loads(candidate)
        except json.JSONDecodeError as exc:
            # Tolerate the most common model slip: a comma before a closing bracket.
            repaired = re.sub(r",\s*([}\]])", r"\1", candidate)
            try:
                return json.loads(repaired)
            except json.JSONDecodeError:
                raise NotFoundException(ErrorCode.PLAN_002, "大模型计划格式无效") from exc

    def _normalize_generated(self, data: dict, today: date, default_deadline: date, req: PlanCreate) -> dict:
        deadline = self._parse_deadline(str(data.get("deadline") or req.deadline or default_deadline.isoformat()))
        if deadline < today:
            deadline = default_deadline
        phases = data.get("phases") if isinstance(data.get("phases"), list) else []
        tasks = data.get("tasks") if isinstance(data.get("tasks"), list) else []
        if not phases or not tasks:
            raise NotFoundException(ErrorCode.PLAN_002, "大模型生成的计划内容不完整，请重试")
        normalized_phases = []
        for index, item in enumerate(phases[:5]):
            start = self._clamp_date(item.get("start_date"), today, deadline)
            end = self._clamp_date(item.get("end_date"), start, deadline)
            normalized_phases.append({
                "phase_number": index + 1,
                "title": str(item.get("title") or f"阶段 {index + 1}")[:256],
                "description": str(item.get("description") or "")[:2000],
                "start_date": start.isoformat(), "end_date": end.isoformat(),
                "estimated_hours": max(self._safe_float(item.get("estimated_hours"), req.daily_hours), 0.5),
            })
        allowed = {"low", "medium", "high", "urgent"}
        normalized_tasks = []
        for item in tasks[:12]:
            title = str(item.get("title") or "").strip()
            if not title:
                continue
            normalized_tasks.append({
                "phase_number": min(max(self._safe_int(item.get("phase_number"), 1), 1), len(normalized_phases)),
                "title": title, "description": str(item.get("description") or "")[:2000],
                "priority": item.get("priority") if item.get("priority") in allowed else req.course_priority,
                "due_date": self._clamp_date(item.get("due_date"), today, deadline).isoformat(),
                "estimated_minutes": min(max(self._safe_int(item.get("estimated_minutes"), 30), 15), 480),
            })
        if not normalized_tasks:
            raise NotFoundException(ErrorCode.PLAN_002, "大模型没有生成可执行任务，请重试")
        if req.deadline:
            source = "input"
        else:
            source = "default" if deadline == default_deadline else "goal"
        return {"deadline": deadline.isoformat(), "deadline_source": source, "note": str(data.get("note") or ""), "phases": normalized_phases, "tasks": normalized_tasks}

    @staticmethod
    def _clamp_date(value, earliest: date, latest: date) -> date:
        try:
            parsed = date.fromisoformat(str(value)[:10])
        except ValueError:
            parsed = earliest
        return min(max(parsed, earliest), latest)

    @staticmethod
    def _safe_float(value, default: float) -> float:
        try:
            return float(value)
        except (TypeError, ValueError):
            return float(default)

    @staticmethod
    def _safe_int(value, default: int) -> int:
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _parse_deadline(value: str) -> date:
        try:
            return date.fromisoformat(value[:10])
        except (ValueError, TypeError):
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
