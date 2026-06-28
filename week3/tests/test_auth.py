import time

import httpx
import jwt
import pytest
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

from week3.server.auth import (
    METADATA_PATH,
    AuthError,
    BearerAuthMiddleware,
    InsufficientScope,
    parse_bearer_token,
    protected_resource_metadata,
    validate_bearer_token,
)
from week3.server.config import Settings
from week3.server.github_client import GitHubClient


SECRET = "dev-only-change-me"
ISSUER = "http://127.0.0.1:8000"
AUDIENCE = "http://127.0.0.1:8000/mcp"
SCOPE = "github-issues:read"


def auth_settings(**overrides):
    values = {
        "mcp_auth_enabled": True,
        "mcp_auth_issuer": ISSUER,
        "mcp_auth_audience": AUDIENCE,
        "mcp_server_url": AUDIENCE,
        "mcp_auth_hs256_secret": SECRET,
        "mcp_auth_required_scope": SCOPE,
    }
    values.update(overrides)
    return Settings(**values)


def make_token(**overrides):
    now = int(time.time())
    payload = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "iat": now,
        "exp": now + 3600,
        "scope": SCOPE,
        "sub": "local-dev-user",
    }
    payload.update(overrides)
    return jwt.encode(payload, SECRET, algorithm="HS256")


async def ok_endpoint(request):
    return JSONResponse({"ok": True})


async def metadata_endpoint(request):
    return JSONResponse(protected_resource_metadata(request.app.state.settings))


def _auth_test_app(settings):
    app = Starlette(
        routes=[
            Route("/mcp", ok_endpoint),
            Route(METADATA_PATH, metadata_endpoint),
        ]
    )
    app.state.settings = settings
    app.add_middleware(BearerAuthMiddleware, settings=settings)
    return app


async def _get(settings, path="/mcp", headers=None):
    transport = httpx.ASGITransport(app=_auth_test_app(settings))
    async with httpx.AsyncClient(
        transport=transport, base_url="http://testserver"
    ) as client:
        return await client.get(path, headers=headers)


@pytest.mark.asyncio
async def test_missing_bearer_token_returns_401():
    response = await _get(auth_settings())

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"].startswith("Bearer ")
    assert "resource_metadata=" in response.headers["WWW-Authenticate"]


@pytest.mark.asyncio
async def test_malformed_bearer_token_returns_401():
    response = await _get(
        auth_settings(), headers={"Authorization": "Bearer not-a-jwt"}
    )

    assert response.status_code == 401
    assert response.json()["error"] == "invalid_token"


@pytest.mark.asyncio
async def test_expired_token_returns_401():
    token = make_token(exp=int(time.time()) - 10)

    response = await _get(
        auth_settings(), headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 401
    assert response.json()["error"] == "invalid_token"


def test_wrong_audience_returns_401():
    token = make_token(aud="http://127.0.0.1:8000/other")

    try:
        validate_bearer_token(token, auth_settings())
    except AuthError as exc:
        assert exc.status_code == 401
    else:
        raise AssertionError("wrong audience token was accepted")


def test_wrong_issuer_returns_401():
    token = make_token(iss="http://issuer.example.invalid")

    try:
        validate_bearer_token(token, auth_settings())
    except AuthError as exc:
        assert exc.status_code == 401
    else:
        raise AssertionError("wrong issuer token was accepted")


def test_missing_scope_returns_403():
    token = make_token(scope="profile")

    try:
        validate_bearer_token(token, auth_settings())
    except InsufficientScope as exc:
        assert exc.status_code == 403
    else:
        raise AssertionError("insufficient scope token was accepted")


def test_valid_token_with_correct_scope_passes():
    token = make_token()
    claims = validate_bearer_token(token, auth_settings())

    assert claims["sub"] == "local-dev-user"
    assert claims["scope"] == SCOPE


@pytest.mark.asyncio
async def test_valid_token_reaches_mcp_app():
    token = make_token()

    response = await _get(
        auth_settings(), headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200
    assert response.json() == {"ok": True}


def test_inbound_mcp_bearer_token_is_not_used_for_github_upstream():
    inbound_token = make_token()
    parse_bearer_token(f"Bearer {inbound_token}")

    github = GitHubClient(auth_settings(github_token="github-upstream-token"))

    try:
        assert github._client.headers["Authorization"] == "Bearer github-upstream-token"
        assert inbound_token not in github._client.headers["Authorization"]
    finally:
        import anyio

        anyio.run(github.aclose)


@pytest.mark.asyncio
async def test_protected_resource_metadata_endpoint_returns_expected_fields():
    settings = auth_settings()

    response = await _get(settings, path=METADATA_PATH)

    assert response.status_code == 200
    assert response.json() == protected_resource_metadata(settings)
    assert response.json()["resource"] == AUDIENCE
    assert response.json()["authorization_servers"] == [ISSUER]
    assert response.json()["bearer_methods_supported"] == ["header"]
