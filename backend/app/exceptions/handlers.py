from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from backend.app.schemas.responses import ErrorResponse


class ApiError(Exception):
    def __init__(self, status, code, message):
        self.status = status
        self.code = code
        self.message = message


def error_response(status, code, message, request_id, details=(), headers=None):
    body = ErrorResponse(code=code, message=message, request_id=request_id, details=list(details))
    return JSONResponse(body.model_dump(mode="json"), status, headers=headers)


async def api_error(request: Request, error: ApiError):
    return error_response(error.status, error.code, error.message, request.state.request_id)


async def validation_error(request: Request, error: RequestValidationError):
    details = [{"field": ".".join(map(str, item["loc"])), "code": item["type"]}
               for item in error.errors()]
    return error_response(422, "invalid_parameters", "Invalid request parameters.",
                          request.state.request_id, details)


async def http_error(request: Request, error: HTTPException):
    message = {404: "Resource not found.", 405: "Method not allowed."}.get(error.status_code, "Request failed.")
    return error_response(error.status_code, f"http_{error.status_code}", message, request.state.request_id,
                          headers=error.headers)
