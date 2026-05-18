"""
Global exception handlers.
Every error returns a consistent envelope:
  {"success": false, "message": "...", "data": null}
Zero unhandled 500s reach the client.
"""
import traceback
from uuid import UUID

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, NoResultFound

from app.core.exceptions import AppException
from app.core.logging import logger


def _resp(success: bool, message: str, data=None, status_code: int = 200) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"success": success, "message": message, "data": data},
    )


def register_exception_handlers(app: FastAPI) -> None:

    @app.exception_handler(AppException)
    async def app_exception_handler(request: Request, exc: AppException):
        return _resp(False, exc.detail, status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        errors = []
        for err in exc.errors():
            field = " -> ".join(str(loc) for loc in err["loc"])
            errors.append(f"{field}: {err['msg']}")
        message = "; ".join(errors)
        return _resp(False, f"Validation error: {message}", status_code=422)

    @app.exception_handler(IntegrityError)
    async def integrity_error_handler(request: Request, exc: IntegrityError):
        msg = str(exc.orig) if exc.orig else str(exc)
        if "unique" in msg.lower() or "duplicate" in msg.lower():
            return _resp(False, "Duplicate entry — resource already exists.", status_code=status.HTTP_409_CONFLICT)
        if "foreign key" in msg.lower():
            return _resp(False, "Referenced resource does not exist.", status_code=status.HTTP_400_BAD_REQUEST)
        logger.error(f"IntegrityError: {msg}")
        return _resp(False, "Database constraint violation.", status_code=status.HTTP_400_BAD_REQUEST)

    @app.exception_handler(ValueError)
    async def value_error_handler(request: Request, exc: ValueError):
        return _resp(False, str(exc), status_code=status.HTTP_400_BAD_REQUEST)

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.error(
            f"Unhandled exception on {request.method} {request.url.path}\n"
            + traceback.format_exc()
        )
        return _resp(
            False,
            "An unexpected error occurred. Our team has been notified.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
