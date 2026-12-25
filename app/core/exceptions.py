"""Domain errors mapped to HTTP responses in one place."""

import json

from fastapi import Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class AppError(Exception):
    status_code = status.HTTP_400_BAD_REQUEST
    code = "bad_request"

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class NotFoundError(AppError):
    status_code = status.HTTP_404_NOT_FOUND
    code = "not_found"


class ConflictError(AppError):
    status_code = status.HTTP_409_CONFLICT
    code = "conflict"


class PermissionDeniedError(AppError):
    status_code = status.HTTP_403_FORBIDDEN
    code = "forbidden"


async def app_error_handler(_: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, AppError):  # pragma: no cover - registered only for AppError
        raise exc
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "code": exc.code},
    )


async def invalid_request_handler(_: Request, exc: Exception) -> Response:
    """Which fields are wrong and why, without the input that FastAPI repeats: it can be a password.

    json.dumps writes ASCII only, so that half of an emoji in a field's name doesn't break the answer.
    """
    if not isinstance(exc, RequestValidationError):  # pragma: no cover - registered only for this one
        raise exc
    problems = [{key: error[key] for key in ("type", "loc", "msg")} for error in exc.errors()]
    return Response(json.dumps({"detail": problems}), 422, media_type="application/json")
