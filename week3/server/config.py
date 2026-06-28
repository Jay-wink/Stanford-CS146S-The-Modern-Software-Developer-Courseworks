from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


DEFAULT_GITHUB_API_BASE_URL = "https://api.github.com"
DEFAULT_GITHUB_TIMEOUT_SECONDS = 10.0
DEFAULT_MCP_HTTP_HOST = "127.0.0.1"
DEFAULT_MCP_HTTP_PORT = 8000
DEFAULT_MCP_SERVER_URL = "http://127.0.0.1:8000/mcp"
DEFAULT_ALLOWED_ORIGINS = ("http://127.0.0.1", "http://localhost")
DEFAULT_MCP_AUTH_ISSUER = "http://127.0.0.1:8000"
DEFAULT_MCP_AUTH_HS256_SECRET = "dev-only-change-me"
DEFAULT_MCP_AUTH_REQUIRED_SCOPE = "github-issues:read"


@dataclass(frozen=True)
class Settings:
    github_token: str | None = None
    github_api_base_url: str = DEFAULT_GITHUB_API_BASE_URL
    github_timeout_seconds: float = DEFAULT_GITHUB_TIMEOUT_SECONDS
    mcp_http_host: str = DEFAULT_MCP_HTTP_HOST
    mcp_http_port: int = DEFAULT_MCP_HTTP_PORT
    mcp_server_url: str = DEFAULT_MCP_SERVER_URL
    allowed_origins: tuple[str, ...] = DEFAULT_ALLOWED_ORIGINS
    mcp_auth_enabled: bool = False
    mcp_auth_issuer: str = DEFAULT_MCP_AUTH_ISSUER
    mcp_auth_audience: str = DEFAULT_MCP_SERVER_URL
    mcp_auth_jwks_url: str | None = None
    mcp_auth_hs256_secret: str = DEFAULT_MCP_AUTH_HS256_SECRET
    mcp_auth_required_scope: str = DEFAULT_MCP_AUTH_REQUIRED_SCOPE


def _parse_allowed_origins(raw: str | None) -> tuple[str, ...]:
    if raw is None:
        return DEFAULT_ALLOWED_ORIGINS
    origins = tuple(
        origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()
    )
    return origins or DEFAULT_ALLOWED_ORIGINS


def _parse_bool(raw: str | None, default: bool = False) -> bool:
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def load_settings() -> Settings:
    load_dotenv()

    token = os.getenv("GITHUB_TOKEN") or None
    base_url = os.getenv("GITHUB_API_BASE_URL") or DEFAULT_GITHUB_API_BASE_URL
    timeout_raw = os.getenv("GITHUB_TIMEOUT_SECONDS")
    http_host = os.getenv("MCP_HTTP_HOST") or DEFAULT_MCP_HTTP_HOST
    http_port_raw = os.getenv("MCP_HTTP_PORT")
    server_url = os.getenv("MCP_SERVER_URL") or DEFAULT_MCP_SERVER_URL
    allowed_origins = _parse_allowed_origins(os.getenv("ALLOWED_ORIGINS"))
    auth_enabled = _parse_bool(os.getenv("MCP_AUTH_ENABLED"))
    auth_issuer = os.getenv("MCP_AUTH_ISSUER") or DEFAULT_MCP_AUTH_ISSUER
    auth_audience = os.getenv("MCP_AUTH_AUDIENCE") or server_url
    auth_jwks_url = os.getenv("MCP_AUTH_JWKS_URL") or None
    auth_hs256_secret = (
        os.getenv("MCP_AUTH_HS256_SECRET") or DEFAULT_MCP_AUTH_HS256_SECRET
    )
    auth_required_scope = (
        os.getenv("MCP_AUTH_REQUIRED_SCOPE") or DEFAULT_MCP_AUTH_REQUIRED_SCOPE
    )

    try:
        timeout = (
            float(timeout_raw)
            if timeout_raw is not None
            else DEFAULT_GITHUB_TIMEOUT_SECONDS
        )
    except ValueError:
        timeout = DEFAULT_GITHUB_TIMEOUT_SECONDS

    if timeout <= 0:
        timeout = DEFAULT_GITHUB_TIMEOUT_SECONDS

    try:
        http_port = (
            int(http_port_raw)
            if http_port_raw is not None
            else DEFAULT_MCP_HTTP_PORT
        )
    except ValueError:
        http_port = DEFAULT_MCP_HTTP_PORT

    if not 1 <= http_port <= 65535:
        http_port = DEFAULT_MCP_HTTP_PORT

    return Settings(
        github_token=token,
        github_api_base_url=base_url.rstrip("/"),
        github_timeout_seconds=timeout,
        mcp_http_host=http_host,
        mcp_http_port=http_port,
        mcp_server_url=server_url,
        allowed_origins=allowed_origins,
        mcp_auth_enabled=auth_enabled,
        mcp_auth_issuer=auth_issuer.rstrip("/"),
        mcp_auth_audience=auth_audience,
        mcp_auth_jwks_url=auth_jwks_url,
        mcp_auth_hs256_secret=auth_hs256_secret,
        mcp_auth_required_scope=auth_required_scope,
    )
