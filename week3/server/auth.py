from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from urllib.parse import urlparse

import jwt
from jwt import PyJWKClient
from jwt.exceptions import InvalidTokenError
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp

from .config import Settings


METADATA_PATH = "/.well-known/oauth-protected-resource"
JWKS_ALGORITHMS = ("RS256", "RS384", "RS512", "ES256", "ES384", "ES512")


class AuthError(Exception):
    status_code = 401
    error = "invalid_token"

    def __init__(self, message: str) -> None:
        super().__init__(message)


class MissingBearerToken(AuthError):
    error = "invalid_request"


class InsufficientScope(AuthError):
    status_code = 403
    error = "insufficient_scope"


def parse_bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise MissingBearerToken("Missing bearer token")

    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token or " " in token.strip():
        raise AuthError("Malformed bearer token")
    return token.strip()


def _scope_values(claims: dict[str, Any]) -> set[str]:
    scope = claims.get("scope")
    if isinstance(scope, str):
        return {item for item in scope.split() if item}
    if isinstance(scope, Sequence) and not isinstance(scope, str):
        return {str(item) for item in scope if item}

    scp = claims.get("scp")
    if isinstance(scp, str):
        return {item for item in scp.split() if item}
    if isinstance(scp, Sequence) and not isinstance(scp, str):
        return {str(item) for item in scp if item}
    return set()


def _decode_hs256(token: str, settings: Settings) -> dict[str, Any]:
    return jwt.decode(
        token,
        settings.mcp_auth_hs256_secret,
        algorithms=["HS256"],
        audience=settings.mcp_auth_audience,
        issuer=settings.mcp_auth_issuer,
        options={"require": ["exp", "iss", "aud"]},
    )


def _decode_jwks(token: str, settings: Settings) -> dict[str, Any]:
    if settings.mcp_auth_jwks_url is None:
        raise AuthError("JWKS URL is not configured")

    header = jwt.get_unverified_header(token)
    algorithm = header.get("alg")
    if algorithm not in JWKS_ALGORITHMS:
        raise AuthError("Unsupported token signing algorithm")

    signing_key = PyJWKClient(settings.mcp_auth_jwks_url).get_signing_key_from_jwt(
        token
    )
    return jwt.decode(
        token,
        signing_key.key,
        algorithms=[algorithm],
        audience=settings.mcp_auth_audience,
        issuer=settings.mcp_auth_issuer,
        options={"require": ["exp", "iss", "aud"]},
    )


def validate_bearer_token(token: str, settings: Settings) -> dict[str, Any]:
    try:
        claims = (
            _decode_jwks(token, settings)
            if settings.mcp_auth_jwks_url
            else _decode_hs256(token, settings)
        )
    except InvalidTokenError as exc:
        raise AuthError("Invalid bearer token") from exc
    except Exception as exc:
        raise AuthError("Invalid bearer token") from exc

    required_scope = settings.mcp_auth_required_scope.strip()
    if required_scope and required_scope not in _scope_values(claims):
        raise InsufficientScope("Bearer token lacks required scope")
    return claims


def _metadata_url(request: Request) -> str:
    return str(request.base_url).rstrip("/") + METADATA_PATH


def _www_authenticate(request: Request, settings: Settings, error: str) -> str:
    parts = [
        "Bearer",
        f'realm="{settings.mcp_auth_audience}"',
        f'error="{error}"',
        f'resource_metadata="{_metadata_url(request)}"',
    ]
    if settings.mcp_auth_required_scope:
        parts.append(f'scope="{settings.mcp_auth_required_scope}"')
    return " ".join(parts)


def _auth_error_response(
    request: Request, settings: Settings, exc: AuthError
) -> JSONResponse:
    headers = {}
    if exc.status_code == 401:
        headers["WWW-Authenticate"] = _www_authenticate(request, settings, exc.error)
    return JSONResponse(
        {"error": exc.error, "error_description": str(exc)},
        status_code=exc.status_code,
        headers=headers,
    )


def protected_resource_metadata(settings: Settings) -> dict[str, Any]:
    metadata: dict[str, Any] = {
        "resource": settings.mcp_auth_audience or settings.mcp_server_url,
        "authorization_servers": [settings.mcp_auth_issuer],
        "bearer_methods_supported": ["header"],
        "resource_documentation": settings.mcp_server_url,
    }
    if settings.mcp_auth_required_scope:
        metadata["scopes_supported"] = [settings.mcp_auth_required_scope]
    if settings.mcp_auth_jwks_url:
        metadata["jwks_uri"] = settings.mcp_auth_jwks_url
    return metadata


def metadata_resource_from_server_url(server_url: str) -> str:
    parsed = urlparse(server_url)
    if not parsed.scheme or not parsed.netloc:
        return METADATA_PATH
    return f"{parsed.scheme}://{parsed.netloc}{METADATA_PATH}"


class BearerAuthMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        super().__init__(app)
        self.settings = settings

    async def dispatch(self, request: Request, call_next) -> Response:
        if (
            not self.settings.mcp_auth_enabled
            or request.url.path != "/mcp"
            or request.method == "OPTIONS"
        ):
            return await call_next(request)

        try:
            token = parse_bearer_token(request.headers.get("Authorization"))
            claims = validate_bearer_token(token, self.settings)
        except AuthError as exc:
            return _auth_error_response(request, self.settings, exc)

        request.state.auth_claims = claims
        return await call_next(request)
