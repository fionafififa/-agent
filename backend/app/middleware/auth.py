"""FastAPI dependency for JWT-based authentication.

Usage:
    @router.get("/protected")
    async def protected_route(current_user: User = Depends(get_current_user)):
        ...
"""

from typing import Optional, Union

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from jose import JWTError

from app.database import get_db
from app.models.user import User
from app.utils.security import decode_token
from app.core.error_codes import ErrorCode

# auto_error=False so we can return a custom error response for
# unauthenticated requests instead of FastAPI's default 403.
bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Extract and validate JWT from Authorization header, return the
    authenticated User ORM object.

    Raises HTTPException with business error codes on failure.
    Uses FastAPI's native HTTPException (not AppException) because
    these errors occur at the dependency-injection layer, before
    the route handler / service layer.
    """
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": ErrorCode.AUTH_002.value,
                "message": "未提供认证令牌",
            },
        )

    token = credentials.credentials

    # Decode and validate JWT
    try:
        payload = decode_token(token)
    except JWTError as e:
        error_code = (
            ErrorCode.AUTH_001.value
            if "expired" in str(e).lower()
            else ErrorCode.AUTH_002.value
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": error_code,
                "message": "认证令牌无效或已过期",
            },
        )

    user_id_str = payload.get("sub")
    if user_id_str is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": ErrorCode.AUTH_002.value,
                "message": "认证令牌无效",
            },
        )

    try:
        user_id = int(user_id_str)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": ErrorCode.AUTH_002.value,
                "message": "认证令牌无效",
            },
        )

    # Look up user in DB
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": ErrorCode.AUTH_002.value,
                "message": "用户不存在",
            },
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": ErrorCode.AUTH_003.value,
                "message": "账号已被禁用",
            },
        )

    return user
