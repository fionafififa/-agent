from enum import Enum


class ErrorCode(str, Enum):
    """Business error codes matching API spec Appendix B."""

    # Auth
    AUTH_001 = "AUTH_001"  # Token expired
    AUTH_002 = "AUTH_002"  # Token invalid
    AUTH_003 = "AUTH_003"  # Permission denied / account disabled

    # User
    USER_001 = "USER_001"  # Username or email already exists
    USER_002 = "USER_002"  # User not found

    # Course
    COURSE_001 = "COURSE_001"  # Course not found
    COURSE_002 = "COURSE_002"  # Not course owner (forbidden)

    # Material
    MATERIAL_001 = "MATERIAL_001"  # Material not found
    MATERIAL_002 = "MATERIAL_002"  # Unsupported file format
    MATERIAL_003 = "MATERIAL_003"  # File size exceeds limit
    MATERIAL_004 = "MATERIAL_004"  # Text extraction failed

    # Chat
    CHAT_001 = "CHAT_001"  # Conversation not found
    CHAT_002 = "CHAT_002"  # LLM call failed
    CHAT_003 = "CHAT_003"  # Course materials not vectorized yet

    # Plan
    PLAN_001 = "PLAN_001"  # Plan not found
    PLAN_002 = "PLAN_002"  # Plan generation failed

    # Task
    TASK_001 = "TASK_001"  # Task not found
