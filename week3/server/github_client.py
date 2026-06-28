from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import re
from typing import Any, Literal

import httpx

from .config import Settings, load_settings
from .errors import (
    GitHubAuthError,
    GitHubClientError,
    GitHubNotFoundError,
    GitHubRateLimitError,
    GitHubServerError,
    GitHubValidationError,
)
from .schemas import IssueComment, IssueDetails, IssueSummary

IssueState = Literal["open", "closed", "all"]
MAX_LIMIT = 50
MIN_LIMIT = 1
LOW_RATE_LIMIT_THRESHOLD = 10


@dataclass(frozen=True)
class RateLimitInfo:
    limit: int | None = None
    remaining: int | None = None
    reset: str | None = None

    def as_metadata(self) -> dict[str, Any]:
        metadata: dict[str, Any] = {}
        if self.limit is not None:
            metadata["rate_limit_limit"] = self.limit
        if self.remaining is not None:
            metadata["rate_limit_remaining"] = self.remaining
            if self.remaining <= LOW_RATE_LIMIT_THRESHOLD:
                metadata["warning"] = "GitHub API rate limit is low."
        if self.reset is not None:
            metadata["rate_limit_reset"] = self.reset
        return metadata


class GitHubClient:
    def __init__(
        self,
        settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings or load_settings()
        self._external_client = http_client is not None
        self.last_rate_limit: RateLimitInfo | None = None
        self._client = http_client or httpx.AsyncClient(
            base_url=self.settings.github_api_base_url,
            timeout=self.settings.github_timeout_seconds,
            headers=self._headers(),
        )

    async def __aenter__(self) -> GitHubClient:
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if not self._external_client:
            await self._client.aclose()

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.settings.github_token:
            headers["Authorization"] = f"Bearer {self.settings.github_token}"
        return headers

    async def list_repo_issues(
        self,
        owner: str,
        repo: str,
        state: IssueState = "open",
        labels: str | Sequence[str] | None = None,
        limit: int = 10,
    ) -> list[IssueSummary]:
        limit = self._validate_limit(limit)
        owner, repo = self._validate_owner_repo(owner, repo)
        self._validate_state(state)

        response = await self._request(
            "GET",
            f"/repos/{owner}/{repo}/issues",
            params={
                "state": state,
                "labels": self._format_labels(labels),
                "per_page": limit,
            },
        )
        issues = [item for item in response.json() if "pull_request" not in item]
        return [self._summary_from_json(item) for item in issues[:limit]]

    async def search_repo_issues(
        self,
        owner: str,
        repo: str,
        query: str,
        state: IssueState = "open",
        labels: str | Sequence[str] | None = None,
        limit: int = 10,
    ) -> list[IssueSummary]:
        limit = self._validate_limit(limit)
        owner, repo = self._validate_owner_repo(owner, repo)
        self._validate_state(state)
        query = query.strip()
        if not query:
            raise GitHubValidationError("query must not be empty")

        qualifiers = [f"repo:{owner}/{repo}", "is:issue", query]
        if state != "all":
            qualifiers.append(f"state:{state}")
        for label in self._label_list(labels):
            qualifiers.append(f'label:"{label}"')

        response = await self._request(
            "GET",
            "/search/issues",
            params={
                "q": " ".join(qualifiers),
                "per_page": limit,
            },
        )
        items = response.json().get("items", [])
        return [self._summary_from_json(item) for item in items[:limit]]

    async def get_issue(self, owner: str, repo: str, issue_number: int) -> IssueDetails:
        owner, repo = self._validate_owner_repo(owner, repo)
        self._validate_issue_number(issue_number)

        response = await self._request(
            "GET",
            f"/repos/{owner}/{repo}/issues/{issue_number}",
        )
        return self._details_from_json(response.json())

    async def list_issue_comments(
        self,
        owner: str,
        repo: str,
        issue_number: int,
        limit: int = 10,
    ) -> list[IssueComment]:
        limit = self._validate_limit(limit)
        owner, repo = self._validate_owner_repo(owner, repo)
        self._validate_issue_number(issue_number)

        response = await self._request(
            "GET",
            f"/repos/{owner}/{repo}/issues/{issue_number}/comments",
            params={"per_page": limit},
        )
        return [self._comment_from_json(item) for item in response.json()[:limit]]

    async def _request(
        self,
        method: str,
        url: str,
        params: dict[str, Any] | None = None,
    ) -> httpx.Response:
        try:
            response = await self._client.request(method, url, params=params)
        except httpx.TimeoutException as exc:
            raise GitHubClientError("GitHub request timed out") from exc
        except httpx.HTTPError as exc:
            raise GitHubClientError("GitHub request failed") from exc

        self.last_rate_limit = self._rate_limit_from_headers(response.headers)
        self._raise_for_status(response)
        return response

    def _raise_for_status(self, response: httpx.Response) -> None:
        status = response.status_code
        if status < 400:
            return

        message = self._error_message(response)
        if status == 401:
            raise GitHubAuthError(message)
        if status == 403 and self._is_rate_limited(response):
            reset_at = response.headers.get("x-ratelimit-reset")
            raise GitHubRateLimitError(
                self._rate_limit_error_message(message, reset_at), reset_at
            )
        if status == 404:
            raise GitHubNotFoundError(message)
        if status == 429:
            reset_at = response.headers.get("x-ratelimit-reset")
            raise GitHubRateLimitError(
                self._rate_limit_error_message(message, reset_at), reset_at
            )
        if 500 <= status <= 599:
            raise GitHubServerError(message)
        raise GitHubClientError(message)

    @staticmethod
    def _error_message(response: httpx.Response) -> str:
        try:
            payload = response.json()
        except ValueError:
            return f"GitHub API returned HTTP {response.status_code}"
        message = payload.get("message")
        if isinstance(message, str) and message:
            return redact_sensitive_text(message)
        return f"GitHub API returned HTTP {response.status_code}"

    @staticmethod
    def _is_rate_limited(response: httpx.Response) -> bool:
        remaining = response.headers.get("x-ratelimit-remaining")
        message = GitHubClient._error_message(response).lower()
        return (
            remaining == "0"
            or response.status_code == 429
            or "rate limit" in message
            or "secondary rate limit" in message
        )

    @staticmethod
    def _rate_limit_error_message(message: str, reset_at: str | None) -> str:
        if reset_at:
            return f"{message}. Rate limit resets at Unix timestamp {reset_at}."
        return message

    @staticmethod
    def _rate_limit_from_headers(headers: httpx.Headers) -> RateLimitInfo | None:
        limit = _parse_int(headers.get("x-ratelimit-limit"))
        remaining = _parse_int(headers.get("x-ratelimit-remaining"))
        reset = headers.get("x-ratelimit-reset")
        if limit is None and remaining is None and reset is None:
            return None
        return RateLimitInfo(limit=limit, remaining=remaining, reset=reset)

    @staticmethod
    def _validate_owner_repo(owner: str, repo: str) -> tuple[str, str]:
        if not owner or not owner.strip():
            raise GitHubValidationError("owner must not be empty")
        if not repo or not repo.strip():
            raise GitHubValidationError("repo must not be empty")
        return owner.strip(), repo.strip()

    @staticmethod
    def _validate_state(state: str) -> None:
        if state not in {"open", "closed", "all"}:
            raise GitHubValidationError("state must be one of: open, closed, all")

    @staticmethod
    def _validate_issue_number(issue_number: int) -> None:
        if issue_number <= 0:
            raise GitHubValidationError("issue_number must be greater than 0")

    @staticmethod
    def _validate_limit(limit: int) -> int:
        return min(max(limit, MIN_LIMIT), MAX_LIMIT)

    @staticmethod
    def _label_list(labels: str | Sequence[str] | None) -> list[str]:
        if labels is None:
            return []
        if isinstance(labels, str):
            return [label.strip() for label in labels.split(",") if label.strip()]
        return [label.strip() for label in labels if label.strip()]

    def _format_labels(self, labels: str | Sequence[str] | None) -> str | None:
        label_list = self._label_list(labels)
        if not label_list:
            return None
        return ",".join(label_list)

    @staticmethod
    def _summary_from_json(item: dict[str, Any]) -> IssueSummary:
        return IssueSummary(
            number=item["number"],
            title=item.get("title", ""),
            state=item.get("state", ""),
            url=item.get("url", ""),
            html_url=item.get("html_url", ""),
            author=(item.get("user") or {}).get("login"),
            labels=[
                label.get("name", "")
                for label in item.get("labels", [])
                if label.get("name")
            ],
            created_at=item.get("created_at"),
            updated_at=item.get("updated_at"),
            comments_count=item.get("comments", 0),
            body=item.get("body"),
        )

    def _details_from_json(self, item: dict[str, Any]) -> IssueDetails:
        summary = self._summary_from_json(item)
        return IssueDetails(**summary.model_dump(), comments=[])

    @staticmethod
    def _comment_from_json(item: dict[str, Any]) -> IssueComment:
        return IssueComment(
            id=item["id"],
            author=(item.get("user") or {}).get("login"),
            body=item.get("body"),
            created_at=item.get("created_at"),
            updated_at=item.get("updated_at"),
            html_url=item.get("html_url"),
        )


def _parse_int(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except ValueError:
        return None


def redact_sensitive_text(value: str) -> str:
    redacted = value
    patterns = [
        r"github_pat_[A-Za-z0-9_]+",
        r"gh[opsu]_[A-Za-z0-9_]+",
        r"(Bearer\s+)[A-Za-z0-9._~+/=-]+",
        r"(token\s+)[A-Za-z0-9._~+/=-]+",
        r"([?&]access_token=)[^&\s]+",
    ]
    for pattern in patterns:
        redacted = re.sub(pattern, _redact_match, redacted, flags=re.IGNORECASE)
    return redacted


def _redact_match(match: re.Match[str]) -> str:
    if match.lastindex:
        return f"{match.group(1)}[REDACTED]"
    return "[REDACTED]"
