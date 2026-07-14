"""Authentication business logic: registration, login."""

import re
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.config import settings
from app.models.user import User
from app.schemas.auth import RegisterRequest, LoginRequest, UserBrief
from app.utils.security import hash_password, verify_password, create_access_token
from app.utils.exceptions import ConflictException, AppException
from app.core.error_codes import ErrorCode


class AuthService:
    """Handles user registration and login. Instanced per-request with
    an async DB session injected by the router."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def register(self, req: RegisterRequest) -> dict:
        """Create a new user account.

        Validates password strength (upper + lower + digit) and ensures
        username/email uniqueness before persisting.
        """
        # Password strength check
        if not re.match(r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d).+$", req.password):
            raise AppException(
                ErrorCode.USER_001,
                "密码必须包含大写字母、小写字母和数字",
                400,
            )

        # Uniqueness check (username OR email)
        existing = await self.db.execute(
            select(User).where(
                (User.username == req.username) | (User.email == req.email)
            )
        )
        if existing.scalar_one_or_none():
            raise ConflictException(
                ErrorCode.USER_001, "用户名或邮箱已存在"
            )

        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        user = User(
            username=req.username,
            email=req.email,
            password_hash=hash_password(req.password),
            role="student",
            created_at=now,
            updated_at=now,
        )
        self.db.add(user)
        await self.db.flush()
        await self.db.refresh(user)

        return {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "created_at": user.created_at,
        }

    async def login(self, req: LoginRequest) -> dict:
        """Authenticate user by email + password and return a JWT token.

        Supports both bcrypt (new users) and SHA256 (seed data) password
        formats through verify_password's dual-mode fallback.
        """
        result = await self.db.execute(
            select(User).where(User.email == req.email)
        )
        user = result.scalar_one_or_none()

        if not user or not verify_password(req.password, user.password_hash):
            raise AppException(
                ErrorCode.AUTH_002, "邮箱或密码错误", 401
            )

        if not user.is_active:
            raise AppException(
                ErrorCode.AUTH_003, "账号已被禁用", 403
            )

        access_token = create_access_token(
            user.id, user.username, user.email, user.role
        )

        return {
            "access_token": access_token,
            "token_type": "Bearer",
            "expires_in": settings.JWT_EXPIRATION_SECONDS,
            "user": UserBrief.model_validate(user).model_dump(),
        }
