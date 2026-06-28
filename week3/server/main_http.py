from __future__ import annotations

import logging
import sys

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
import uvicorn

from .auth import (
    METADATA_PATH,
    BearerAuthMiddleware,
    protected_resource_metadata,
)
from .config import Settings, load_settings
from .tools import register_tools


def _allowed_hosts(settings: Settings) -> list[str]:
    host = settings.mcp_http_host
    return [
        f"{host}:*",
        "127.0.0.1:*",
        "localhost:*",
        "[::1]:*",
    ]


def _origin_variants(origins: tuple[str, ...]) -> list[str]:
    variants: list[str] = []
    for origin in origins:
        variants.append(origin)
        if origin in {"http://127.0.0.1", "http://localhost", "http://[::1]"}:
            variants.append(f"{origin}:*")
    return list(dict.fromkeys(variants))


def create_mcp_server(settings: Settings | None = None) -> FastMCP:
    resolved = settings or load_settings()
    mcp = FastMCP(
        "github-issues",
        host=resolved.mcp_http_host,
        port=resolved.mcp_http_port,
        streamable_http_path="/mcp",
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=_allowed_hosts(resolved),
            allowed_origins=_origin_variants(resolved.allowed_origins),
        ),
    )
    register_tools(mcp)
    return mcp


def create_app(settings: Settings | None = None) -> Starlette:
    resolved = settings or load_settings()
    app = create_mcp_server(resolved).streamable_http_app()

    async def oauth_protected_resource(request: Request) -> JSONResponse:
        return JSONResponse(protected_resource_metadata(resolved))

    app.add_route(METADATA_PATH, oauth_protected_resource, methods=["GET"])
    app.add_middleware(BearerAuthMiddleware, settings=resolved)
    return app


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stderr,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    settings = load_settings()
    uvicorn.run(
        create_app(settings),
        host=settings.mcp_http_host,
        port=settings.mcp_http_port,
    )


if __name__ == "__main__":
    main()
