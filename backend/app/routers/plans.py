"""Study plan routes."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.middleware.auth import get_current_user
from app.models.user import User
from app.schemas.common import paginated_response, success_response
from app.schemas.plan import PhaseUpdate, PlanCreate
from app.services.plan_service import PlanService

router = APIRouter(prefix="/courses/{course_id}/plans", tags=["计划"])


@router.post("", status_code=201)
async def create_plan(
    course_id: int,
    req: PlanCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Generate a study plan for the current course."""
    result = await PlanService(db).create(current_user.id, course_id, req)
    return success_response(result, "学习计划已生成", 201)


@router.get("")
async def list_plans(
    course_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List study plans for the current course."""
    items, total = await PlanService(db).list_plans(
        current_user.id, course_id, page, page_size
    )
    return paginated_response(items, total, page, page_size)


@router.get("/{plan_id}")
async def get_plan(
    course_id: int,
    plan_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get one plan with phases and linked tasks."""
    result = await PlanService(db).get_detail(current_user.id, course_id, plan_id)
    return success_response(result)


@router.patch("/{plan_id}/phases/{phase_id}")
async def update_phase(
    course_id: int,
    plan_id: int,
    phase_id: int,
    req: PhaseUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update a phase completion status."""
    result = await PlanService(db).update_phase(
        current_user.id, course_id, plan_id, phase_id, req
    )
    return success_response(result, "阶段状态已更新")


@router.patch("/{plan_id}/archive")
async def archive_plan(
    course_id: int,
    plan_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Archive a plan."""
    result = await PlanService(db).archive(current_user.id, course_id, plan_id)
    return success_response(result, "计划已归档")