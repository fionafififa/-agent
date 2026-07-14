"""Auth-related Pydantic schemas (request + response shapes)."""

from pydantic import BaseModel, EmailStr, Field
from typing import Optional


class RegisterRequest(BaseModel):
    """Registration form. Password strength (upper + lower + digit) is
    validated in the service layer so we can return a friendly error
    message in Chinese."""

    username: str = Field(
        ...,
        min_length=3,
        max_length=64,
        pattern=r"^[a-zA-Z0-9_一-鿿]+$",
        description="3-64 characters: letters, digits, underscore, Chinese",
    )
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)


class LoginRequest(BaseModel):
    """Login credentials."""

    email: EmailStr
    password: str


class UserBrief(BaseModel):
    """Minimal user info returned inside the login response."""

    id: int
    username: str
    email: str
    avatar_url: Optional[str] = None
    role: str

    model_config = {"from_attributes": True}
