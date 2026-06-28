from __future__ import annotations

from typing import Any, Literal

from mcp.server.fastmcp import FastMCP

from .errors import (
    GitHubAuthError,
    GitHubClientError,
    GitHubNotFoundError,
    GitHubRateLimitError,
    GitHubServerError,
    GitHubValidationError,
)
from .github_client import (
    GitHubClient,
    IssueState,
    MAX_LIMIT,
    MIN_LIMIT,
    RateLimitInfo,
    redact_sensitive_text,
)


def _clamp_count(value: int) -> int:
    return min(max(value, MIN_LIMIT), MAX_LIMIT)


def _clean_owner_repo(owner: str, repo: str) -> tuple[str, str]:
    return owner.strip(), repo.strip()


def _rate_limit_metadata(rate_limit: RateLimitInfo | None) -> dict[str, Any]:
    if rate_limit is None:
        return {}
    return rate_limit.as_metadata()


def _success(
    owner: str,
    repo: str,
    issues: list[dict[str, Any]],
    filters: dict[str, Any],
    query: str | None = None,
    rate_limit: RateLimitInfo | None = None,
) -> dict[str, Any]:
    metadata = {
        "owner": owner,
        "repo": repo,
        "filters": filters,
        "count": len(issues),
    }
    metadata.update(_rate_limit_metadata(rate_limit))
    if query is not None:
        metadata["query"] = query
    result: dict[str, Any] = {"ok": True, "metadata": metadata, "issues": issues}
    if not issues:
        result["message"] = "No matching issues found."
    return result


def _error_response(exc: Exception) -> dict[str, Any]:
    error_type = "github_client_error"
    if isinstance(exc, GitHubValidationError):
        error_type = "validation_error"
    elif isinstance(exc, GitHubAuthError):
        error_type = "github_auth_error"
    elif isinstance(exc, GitHubRateLimitError):
        error_type = "github_rate_limit_error"
    elif isinstance(exc, GitHubNotFoundError):
        error_type = "github_not_found_error"
    elif isinstance(exc, GitHubServerError):
        error_type = "github_server_error"

    details: dict[str, Any] = {}
    if isinstance(exc, GitHubRateLimitError) and exc.reset_at:
        details["rate_limit_reset"] = exc.reset_at

    return {
        "ok": False,
        "error": {
            "type": error_type,
            "message": redact_sensitive_text(str(exc)) or "GitHub request failed.",
            "details": details,
        },
    }


async def list_repo_issues_tool(
    owner: str,
    repo: str,
    state: IssueState = "open",
    labels: str | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    try:
        clean_owner, clean_repo = _clean_owner_repo(owner, repo)
        clamped_limit = _clamp_count(limit)
        async with GitHubClient() as client:
            issues = await client.list_repo_issues(owner, repo, state, labels, limit)
            rate_limit = client.last_rate_limit
        return _success(
            clean_owner,
            clean_repo,
            [issue.model_dump(mode="json") for issue in issues],
            {"state": state, "labels": labels, "limit": clamped_limit},
            rate_limit=rate_limit,
        )
    except GitHubClientError as exc:
        return _error_response(exc)


async def search_repo_issues_tool(
    owner: str,
    repo: str,
    query: str,
    state: IssueState = "open",
    labels: str | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    try:
        clean_owner, clean_repo = _clean_owner_repo(owner, repo)
        clamped_limit = _clamp_count(limit)
        clean_query = query.strip()
        async with GitHubClient() as client:
            issues = await client.search_repo_issues(
                owner, repo, query, state, labels, limit
            )
            rate_limit = client.last_rate_limit
        return _success(
            clean_owner,
            clean_repo,
            [issue.model_dump(mode="json") for issue in issues],
            {"state": state, "labels": labels, "limit": clamped_limit},
            query=clean_query,
            rate_limit=rate_limit,
        )
    except GitHubClientError as exc:
        return _error_response(exc)


async def get_issue_details_tool(
    owner: str,
    repo: str,
    issue_number: int,
    include_comments: bool = True,
    max_comments: int = 10,
) -> dict[str, Any]:
    try:
        clean_owner, clean_repo = _clean_owner_repo(owner, repo)
        comment_limit = _clamp_count(max_comments)
        async with GitHubClient() as client:
            issue = await client.get_issue(owner, repo, issue_number)
            if include_comments:
                issue.comments = await client.list_issue_comments(
                    owner, repo, issue_number, comment_limit
                )
            rate_limit = client.last_rate_limit
        metadata: dict[str, Any] = {
            "owner": clean_owner,
            "repo": clean_repo,
            "filters": {
                "issue_number": issue_number,
                "include_comments": include_comments,
                "max_comments": comment_limit,
            },
            "count": 1,
            "issue_number": issue_number,
            "include_comments": include_comments,
            "max_comments": comment_limit,
            "comment_count": len(issue.comments),
        }
        metadata.update(_rate_limit_metadata(rate_limit))
        return {
            "ok": True,
            "metadata": metadata,
            "issue": issue.model_dump(mode="json"),
        }
    except GitHubClientError as exc:
        return _error_response(exc)


def register_tools(mcp: FastMCP) -> None:
    @mcp.tool(
        name="list_repo_issues",
        description=(
            "List read-only GitHub issues for a repository. Supports state, "
            "comma-separated labels, and a result limit."
        ),
    )
    async def list_repo_issues(
        owner: str,
        repo: str,
        state: Literal["open", "closed", "all"] = "open",
        labels: str | None = None,
        limit: int = 10,
    ) -> dict[str, Any]:
        return await list_repo_issues_tool(owner, repo, state, labels, limit)

    @mcp.tool(
        name="search_repo_issues",
        description=(
            "Search read-only GitHub issues within one repository by keyword. "
            "Supports state, comma-separated labels, and a result limit."
        ),
    )
    async def search_repo_issues(
        owner: str,
        repo: str,
        query: str,
        state: Literal["open", "closed", "all"] = "open",
        labels: str | None = None,
        limit: int = 10,
    ) -> dict[str, Any]:
        return await search_repo_issues_tool(owner, repo, query, state, labels, limit)

    @mcp.tool(
        name="get_issue_details",
        description=(
            "Fetch read-only details for one GitHub issue, optionally including "
            "recent comments."
        ),
    )
    async def get_issue_details(
        owner: str,
        repo: str,
        issue_number: int,
        include_comments: bool = True,
        max_comments: int = 10,
    ) -> dict[str, Any]:
        return await get_issue_details_tool(
            owner, repo, issue_number, include_comments, max_comments
        )
