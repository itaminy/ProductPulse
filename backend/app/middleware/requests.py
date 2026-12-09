import logging
from time import perf_counter
from uuid import uuid4

import psycopg
from sqlalchemy import exc as sa_error
from starlette.datastructures import MutableHeaders

from backend.app.exceptions.handlers import error_response


LOG = logging.getLogger("uvicorn.error.productpulse.api")


class RequestMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        start = perf_counter()
        status = None

        async def send_response(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_response)
        except Exception as error:
            if status is not None:
                raise
            original = error.orig if isinstance(error, sa_error.DBAPIError) else error
            if isinstance(original, psycopg.errors.QueryCanceled):
                code, label, message = 504, "query_timeout", "The database query exceeded its time limit."
            elif isinstance(original, (psycopg.OperationalError, sa_error.TimeoutError)):
                code, label, message = 503, "database_unavailable", "The database is temporarily unavailable."
            else:
                code, label, message = 500, "internal_error", "An internal error occurred."
            LOG.error("request_id=%s failure=%s type=%s", request_id, label, type(original).__name__)
            response = error_response(code, label, message, request_id)
            await response(scope, receive, send_response)
        finally:
            route = scope.get("route")
            LOG.info("request_id=%s method=%s route=%s status=%s duration_ms=%.1f", request_id,
                     scope["method"], getattr(route, "path", "-"), status, (perf_counter() - start) * 1000)
