"""Search routes for materials and lightweight global search."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.middleware.auth import get_current_user
from app.models.course import Course
from app.models.material import Material
from app.models.material_chunk import MaterialChunk
from app.models.study_plan import StudyPlan
from app.models.task import Task
from app.models.user import User
from app.schemas.common import paginated_response, success_response

router = APIRouter(prefix="/search", tags=["检索"])


@router.get("/materials")
async def search_materials(
    q: str = Query(..., min_length=1, max_length=256),
    course_id: Optional[int] = Query(None),
    material_type: Optional[str] = Query(None, max_length=50),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Search current user's material titles and extracted chunks."""
    conditions = [Material.user_id == current_user.id]
    if course_id is not None:
        conditions.append(Material.course_id == course_id)
    if material_type:
        conditions.append(Material.material_type == material_type)

    keyword = f"%{q}%"
    match_condition = or_(
        Material.title.like(keyword),
        Material.raw_text.like(keyword),
        MaterialChunk.chunk_text.like(keyword),
    )

    base = (
        select(Material, Course.name, MaterialChunk)
        .join(Course, Course.id == Material.course_id)
        .outerjoin(MaterialChunk, MaterialChunk.material_id == Material.id)
        .where(*conditions, match_condition)
    )
    total = (
        await db.execute(
            select(func.count(func.distinct(Material.id)))
            .select_from(Material)
            .outerjoin(MaterialChunk, MaterialChunk.material_id == Material.id)
            .where(*conditions, match_condition)
        )
    ).scalar() or 0
    result = await db.execute(
        base.order_by(Material.updated_at.desc(), MaterialChunk.chunk_index)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )

    seen = set()
    items = []
    for material, course_name, chunk in result.all():
        if material.id in seen:
            continue
        seen.add(material.id)
        matched_text = chunk.chunk_text if chunk else material.raw_text or material.title
        items.append({
            "material_id": material.id,
            "material_title": material.title,
            "course_id": material.course_id,
            "course_name": course_name,
            "material_type": material.material_type,
            "matched_chunk": {
                "chunk_id": chunk.id if chunk else None,
                "chunk_text": (matched_text or "")[:500],
                "page_number": chunk.page_number if chunk else None,
            },
        })
    return paginated_response(items, total, page, page_size)


@router.get("/all")
async def search_all(
    q: str = Query(..., min_length=1, max_length=256),
    course_id: Optional[int] = Query(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Lightweight combined search across materials, tasks, and plans."""
    keyword = f"%{q}%"
    course_conditions = [Course.user_id == current_user.id]
    if course_id is not None:
        course_conditions.append(Course.id == course_id)

    material_result = await db.execute(
        select(Material, Course.name)
        .join(Course, Course.id == Material.course_id)
        .where(*course_conditions, or_(Material.title.like(keyword), Material.raw_text.like(keyword)))
        .order_by(Material.updated_at.desc())
        .limit(5)
    )
    task_result = await db.execute(
        select(Task, Course.name)
        .join(Course, Course.id == Task.course_id)
        .where(*course_conditions, or_(Task.title.like(keyword), Task.description.like(keyword)))
        .order_by(Task.updated_at.desc())
        .limit(5)
    )
    plan_result = await db.execute(
        select(StudyPlan, Course.name)
        .join(Course, Course.id == StudyPlan.course_id)
        .where(*course_conditions, StudyPlan.goal.like(keyword))
        .order_by(StudyPlan.updated_at.desc())
        .limit(5)
    )

    return success_response({
        "materials": [
            {
                "id": material.id,
                "title": material.title,
                "course_id": material.course_id,
                "course_name": course_name,
                "type": material.material_type,
            }
            for material, course_name in material_result.all()
        ],
        "tasks": [
            {
                "id": task.id,
                "title": task.title,
                "course_id": task.course_id,
                "course_name": course_name,
                "status": task.status,
                "due_date": task.due_date,
            }
            for task, course_name in task_result.all()
        ],
        "plans": [
            {
                "id": plan.id,
                "goal": plan.goal,
                "course_id": plan.course_id,
                "course_name": course_name,
                "status": plan.status,
                "deadline": plan.deadline,
            }
            for plan, course_name in plan_result.all()
        ],
    })