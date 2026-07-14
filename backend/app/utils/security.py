"""JWT token creation/verification and password hashing utilities."""

from datetime import datetime, timedelta, timezone
from jose import jwt, JWTError
from passlib.context import CryptContext
import hashlib
from app.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt. Used for new registrations."""
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against a stored hash.

    Tries bcrypt first (for new users), then falls back to SHA256
    (for seed data created by init_db.py). This dual-path approach
    ensures backward compatibility with the demo_student account.
    """
    # Try bcrypt
    try:
        if pwd_context.verify(plain_password, hashed_password):
            return True
    except (ValueError, TypeError):
        pass

    # Fallback: SHA256 for legacy seed data
    sha256_hash = hashlib.sha256(plain_password.encode()).hexdigest()
    return sha256_hash == hashed_password


def create_access_token(
    user_id: int, username: str, email: str, role: str
) -> str:
    """Create a JWT access token with 24-hour expiration.

    Payload: {sub, username, email, role, iat, exp}
    """
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "username": username,
        "email": email,
        "role": role,
        "iat": now,
        "exp": now + timedelta(seconds=settings.JWT_EXPIRATION_SECONDS),
    }
    return jwt.encode(
        payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM
    )


def decode_token(token: str) -> dict:
    """Decode and validate a JWT token. Raises JWTError on failure."""
    return jwt.decode(
        token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
    )
