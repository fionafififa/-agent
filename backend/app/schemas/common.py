"""Common response envelope helpers and pagination models.

All API responses follow the uniform envelope:
    {"code": N, "message": "...", "data": {...}}

Pagination responses nest the envelope:
    {"code": 200, "data": {"items": [...], "total": N, "page": N, "page_size": N}}
"""

from typing import Any, List

# No Pydantic models here — these are plain dict-builders for flexibility.
# Routes call them inline; the return type is a dict that FastAPI
# serializes to JSON directly.


def success_response(
    data: Any = None, message: str = "success", code: int = 200
) -> dict:
    """Build a standard success response envelope."""
    return {"code": code, "message": message, "data": data}


def paginated_response(
    items: List[Any], total: int, page: int, page_size: int
) -> dict:
    """Build a paginated list response envelope."""
    return {
        "code": 200,
        "message": "success",
        "data": {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
        },
    }
