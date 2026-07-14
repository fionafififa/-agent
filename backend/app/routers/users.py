"""User routes: profile and dashboard."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.middleware.auth import get_current_user
from app.models.user import User
from app.schemas.user import UserUpdate
from app.schemas.common import success_response
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["用户"])


@router.get("/me")
async def get_me(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get the current authenticated user's profile with course count."""
    result = await UserService(db).get_profile(current_user.id)
    return success_response(result)


@router.patch("/me")
async def update_me(
    req: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update current user's username and/or avatar_url."""
    result = await UserService(db).update_profile(current_user.id, req)
    return success_response(result, "更新成功")


@router.get("/me/dashboard")
async def get_dashboard(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get personal dashboard with stats and today's pending tasks."""
    result = await UserService(db).get_dashboard(current_user.id)
    return success_response(result)
