"""FastAPI middleware for correlation-ID tracing."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from atlas_service.infrastructure.tracing import get_tracer
from atlas_service.logging_setup import set_trace_context

_CallNext = Callable[[Request], Awaitable[Response]]


class TracingMiddleware(BaseHTTPMiddleware):
    """Generates a trace_id per request, records a span, and sets the response header."""

    async def dispatch(self, request: Request, call_next: _CallNext) -> Response:
        tracer = get_tracer()
        trace_id = tracer.generate_trace_id()
        request.state.trace_id = trace_id
        set_trace_context(trace_id)
        span = tracer.start_span("http.request", trace_id=trace_id)
        try:
            response: Response = await call_next(request)
            tracer.end_span(span, success=True)
        except Exception as exc:
            tracer.end_span(span, success=False, error=str(exc))
            raise
        finally:
            set_trace_context("")
        response.headers["X-Trace-Id"] = trace_id
        return response
