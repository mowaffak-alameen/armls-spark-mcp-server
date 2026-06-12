from __future__ import annotations

import contextlib
import hmac
from collections.abc import AsyncIterator, Awaitable, Callable

from mcp.server.fastmcp import FastMCP
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount, Route

from .config import get_settings
from .mock_client import MockSparkClient
from .spark_client import SparkBackend, SparkClient
from .tools import register_tools

settings = get_settings()
spark: SparkBackend = MockSparkClient() if settings.spark_mock_mode else SparkClient(settings)

# Modern remote MCP transport. The /mcp mount exposes a Streamable HTTP endpoint.
mcp = FastMCP(
    "ARMLS Spark MCP",
    stateless_http=True,
    json_response=True,
    streamable_http_path="/",
)
register_tools(mcp, spark)


class BearerAuthMiddleware(BaseHTTPMiddleware):
    """Simple bearer-token protection for compatible MCP clients.

    This is useful for MCP Inspector, gateways, and clients that can send custom headers.
    Claude.ai hosted connectors currently require OAuth-compatible auth or no-auth mode;
    they do not support user-pasted static bearer tokens. If the token is unset, this
    middleware is disabled for local development and connector compatibility testing.
    """

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if request.url.path in {"/", "/health", "/ready"}:
            return await call_next(request)

        expected_token = settings.bearer_token
        if not expected_token:
            return await call_next(request)

        supplied = request.headers.get("authorization", "")
        if not is_authorized_bearer_header(supplied, expected_token):
            return JSONResponse({"error": "unauthorized"}, status_code=401)

        return await call_next(request)


async def health(_: Request) -> JSONResponse:
    return JSONResponse({"status": "ok", "service": "armls-spark-mcp"})


async def ready(_: Request) -> JSONResponse:
    # Keep this lightweight. A real Spark auth probe can be added as a separate admin tool.
    return JSONResponse({"status": "ready", "mcp_endpoint": "/mcp", "legacy_sse_endpoint": "/sse"})


@contextlib.asynccontextmanager
async def lifespan(_: Starlette) -> AsyncIterator[None]:
    async with contextlib.AsyncExitStack() as stack:
        await stack.enter_async_context(mcp.session_manager.run())
        try:
            yield
        finally:
            await spark.aclose()


def _middleware() -> list[Middleware]:
    middleware: list[Middleware] = [Middleware(BearerAuthMiddleware)]
    origins = settings.cors_origins
    if origins:
        middleware.append(
            Middleware(
                CORSMiddleware,
                allow_origins=origins,
                allow_methods=["GET", "POST", "DELETE"],
                allow_headers=["Authorization", "Content-Type", "Mcp-Session-Id"],
                expose_headers=["Mcp-Session-Id"],
            )
        )
    return middleware


def is_authorized_bearer_header(supplied_header: str, expected_token: str | None) -> bool:
    if not expected_token:
        return True

    scheme, separator, token = supplied_header.partition(" ")
    if not separator or scheme.lower() != "bearer":
        return False
    return hmac.compare_digest(token.strip(), expected_token)


app = Starlette(
    routes=[
        Route("/", health, methods=["GET"]),
        Route("/health", health, methods=["GET"]),
        Route("/ready", ready, methods=["GET"]),
        Mount("/mcp", app=mcp.streamable_http_app()),
        # Legacy compatibility for clients that still require HTTP+SSE.
        Mount("/sse", app=mcp.sse_app()),
    ],
    middleware=_middleware(),
    lifespan=lifespan,
)
