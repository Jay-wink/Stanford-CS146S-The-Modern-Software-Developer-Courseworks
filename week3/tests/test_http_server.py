import pytest

from week3.server.config import Settings, load_settings
from week3.server.main_http import create_app, create_mcp_server


def test_http_config_defaults(monkeypatch):
    monkeypatch.delenv("MCP_HTTP_HOST", raising=False)
    monkeypatch.delenv("MCP_HTTP_PORT", raising=False)
    monkeypatch.delenv("MCP_SERVER_URL", raising=False)
    monkeypatch.delenv("ALLOWED_ORIGINS", raising=False)
    monkeypatch.delenv("MCP_AUTH_ENABLED", raising=False)
    monkeypatch.delenv("MCP_AUTH_ISSUER", raising=False)
    monkeypatch.delenv("MCP_AUTH_AUDIENCE", raising=False)
    monkeypatch.delenv("MCP_AUTH_JWKS_URL", raising=False)
    monkeypatch.delenv("MCP_AUTH_HS256_SECRET", raising=False)
    monkeypatch.delenv("MCP_AUTH_REQUIRED_SCOPE", raising=False)

    settings = load_settings()

    assert settings.mcp_http_host == "127.0.0.1"
    assert settings.mcp_http_port == 8000
    assert settings.mcp_server_url == "http://127.0.0.1:8000/mcp"
    assert settings.allowed_origins == ("http://127.0.0.1", "http://localhost")
    assert settings.mcp_auth_enabled is False
    assert settings.mcp_auth_issuer == "http://127.0.0.1:8000"
    assert settings.mcp_auth_audience == "http://127.0.0.1:8000/mcp"
    assert settings.mcp_auth_jwks_url is None
    assert settings.mcp_auth_required_scope == "github-issues:read"


def test_http_config_reads_environment(monkeypatch):
    monkeypatch.setenv("MCP_HTTP_HOST", "localhost")
    monkeypatch.setenv("MCP_HTTP_PORT", "9000")
    monkeypatch.setenv("MCP_SERVER_URL", "http://localhost:9000/mcp")
    monkeypatch.setenv("ALLOWED_ORIGINS", "http://localhost, http://127.0.0.1/")
    monkeypatch.setenv("MCP_AUTH_ENABLED", "true")
    monkeypatch.setenv("MCP_AUTH_ISSUER", "https://auth.example.test/")
    monkeypatch.setenv("MCP_AUTH_AUDIENCE", "https://mcp.example.test/mcp")
    monkeypatch.setenv("MCP_AUTH_JWKS_URL", "https://auth.example.test/jwks.json")
    monkeypatch.setenv("MCP_AUTH_HS256_SECRET", "local-secret")
    monkeypatch.setenv("MCP_AUTH_REQUIRED_SCOPE", "issues:read")

    settings = load_settings()

    assert settings.mcp_http_host == "localhost"
    assert settings.mcp_http_port == 9000
    assert settings.mcp_server_url == "http://localhost:9000/mcp"
    assert settings.allowed_origins == ("http://localhost", "http://127.0.0.1")
    assert settings.mcp_auth_enabled is True
    assert settings.mcp_auth_issuer == "https://auth.example.test"
    assert settings.mcp_auth_audience == "https://mcp.example.test/mcp"
    assert settings.mcp_auth_jwks_url == "https://auth.example.test/jwks.json"
    assert settings.mcp_auth_hs256_secret == "local-secret"
    assert settings.mcp_auth_required_scope == "issues:read"


@pytest.mark.asyncio
async def test_http_mcp_server_registers_required_tools():
    mcp = create_mcp_server(Settings())
    registered_tools = await mcp.list_tools()

    assert {tool.name for tool in registered_tools} == {
        "list_repo_issues",
        "search_repo_issues",
        "get_issue_details",
    }


def test_http_app_mounts_mcp_endpoint():
    app = create_app(Settings())

    assert any(getattr(route, "path", None) == "/mcp" for route in app.routes)
    assert any(
        getattr(route, "path", None) == "/.well-known/oauth-protected-resource"
        for route in app.routes
    )


def test_http_transport_security_allows_local_origins_and_hosts():
    mcp = create_mcp_server(Settings())
    security = mcp.settings.transport_security

    assert security is not None
    assert security.enable_dns_rebinding_protection is True
    assert "127.0.0.1:*" in security.allowed_hosts
    assert "localhost:*" in security.allowed_hosts
    assert "http://127.0.0.1:*" in security.allowed_origins
    assert "http://localhost:*" in security.allowed_origins
