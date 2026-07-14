"""Authentication routes: register, login, logout."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.auth import RegisterRequest, LoginRequest
from app.schemas.common import success_response
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["认证"])


@router.post("/register", status_code=201)
async def register(
    req: RegisterRequest, db: AsyncSession = Depends(get_db)
):
    """Register a new user account.

    Username: 3-64 chars (letters, digits, underscore, Chinese).
    Password: 8-128 chars, must contain uppercase, lowercase, and digit.
    """
    result = await AuthService(db).register(req)
    return success_response(result, "注册成功", 201)


@router.post("/login")
async def login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    """Authenticate and return a JWT access token (valid 24 hours)."""
    result = await AuthService(db).login(req)
    return success_response(result, "登录成功")


@router.post("/logout")
async def logout():
    """MVP logout — no server-side token invalidation yet.
    The client is expected to discard the token.
    """
    return success_response(None, "已退出登录")
