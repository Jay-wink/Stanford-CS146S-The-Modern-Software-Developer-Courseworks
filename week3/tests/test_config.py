from week3.server.config import DEFAULT_GITHUB_API_BASE_URL, load_settings


def test_config_defaults(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_API_BASE_URL", raising=False)
    monkeypatch.delenv("GITHUB_TIMEOUT_SECONDS", raising=False)

    settings = load_settings()

    assert settings.github_token is None
    assert settings.github_api_base_url == DEFAULT_GITHUB_API_BASE_URL
    assert settings.github_timeout_seconds == 10
