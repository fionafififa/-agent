from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from app.core.error_codes import ErrorCode


class AppException(Exception):
    """Base application exception with error code and status code.

    Raised by service layer for expected business errors. Caught by the
    global exception handler registered in main.py.
    """

    def __init__(self, code: ErrorCode, message: str, status_code: int = 400):
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class NotFoundException(AppException):
    """Resource not found (404)."""

    def __init__(self, code: ErrorCode, message: str = "资源不存在"):
        super().__init__(code, message, 404)


class ConflictException(AppException):
    """Resource conflict — e.g. duplicate username (409)."""

    def __init__(self, code: ErrorCode, message: str = "资源冲突"):
        super().__init__(code, message, 409)


class ForbiddenException(AppException):
    """Action not permitted (403)."""

    def __init__(self, code: ErrorCode, message: str = "无权限"):
        super().__init__(code, message, 403)


def register_exception_handlers(app):
    """Register all custom exception handlers on a FastAPI app instance."""

    @app.exception_handler(AppException)
    async def app_exception_handler(request: Request, exc: AppException):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "code": exc.status_code,
                "message": exc.message,
                "detail": exc.code.value,
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ):
        errors = []
        for error in exc.errors():
            field = ".".join(str(loc) for loc in error["loc"])
            msg = error["msg"]
            errors.append(f"{field}: {msg}")

        return JSONResponse(
            status_code=422,
            content={
                "code": 422,
                "message": "请求参数校验失败",
                "detail": "; ".join(errors),
            },
        )

    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        # In production, replace with proper logging
        return JSONResponse(
            status_code=500,
            content={
                "code": 500,
                "message": "服务器内部错误",
                "detail": str(exc),
            },
        )
