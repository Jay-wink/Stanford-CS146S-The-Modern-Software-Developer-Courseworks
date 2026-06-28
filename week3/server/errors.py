from __future__ import annotations


class GitHubClientError(Exception):
    """Base exception for GitHub client failures."""


class GitHubNotFoundError(GitHubClientError):
    """Raised when GitHub returns 404."""


class GitHubAuthError(GitHubClientError):
    """Raised when GitHub rejects authentication."""


class GitHubRateLimitError(GitHubClientError):
    """Raised when GitHub rate limiting blocks the request."""

    def __init__(self, message: str, reset_at: str | None = None) -> None:
        super().__init__(message)
        self.reset_at = reset_at


class GitHubServerError(GitHubClientError):
    """Raised for GitHub 5xx responses."""


class GitHubValidationError(GitHubClientError):
    """Raised for invalid client input before contacting GitHub."""
