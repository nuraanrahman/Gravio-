"""
middleware.py — request-id + structured access logging, copied from
day_9_observable_chat. Registration order in main.py matters (see comment
there): RequestIDMiddleware must run first on every request.
"""
import logging
import time
import traceback
import uuid

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.logging import request_id_var

logger = logging.getLogger(__name__)


class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        req_id = str(uuid.uuid4())
        token = request_id_var.set(req_id)
        try:
            response: Response = await call_next(request)
        finally:
            request_id_var.reset(token)
        response.headers["X-Request-ID"] = req_id
        return response


class LoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        logger.info("Request received", extra={
            "event": "request_start", "method": request.method, "path": request.url.path,
        })
        start = time.perf_counter()
        try:
            response: Response = await call_next(request)
            duration_ms = (time.perf_counter() - start) * 1000
            logger.info("Request finished", extra={
                "event": "request_end", "method": request.method, "path": request.url.path,
                "status_code": response.status_code, "duration_ms": round(duration_ms, 2),
            })
            return response
        except Exception as exc:
            duration_ms = (time.perf_counter() - start) * 1000
            logger.error("Request failed with unhandled exception", extra={
                "event": "request_error", "method": request.method, "path": request.url.path,
                "duration_ms": round(duration_ms, 2), "error_type": type(exc).__name__,
                "traceback": traceback.format_exc(),
            })
            raise
