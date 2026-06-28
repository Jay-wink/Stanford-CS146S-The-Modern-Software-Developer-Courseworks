import httpx
import pytest
import respx

from week3.server.config import Settings
from week3.server.errors import (
    GitHubAuthError,
    GitHubClientError,
    GitHubNotFoundError,
    GitHubRateLimitError,
    GitHubServerError,
    GitHubValidationError,
)
from week3.server.github_client import GitHubClient


BASE_URL = "https://api.github.test"


def issue_payload(number=1, title="Issue title", body="Issue body"):
    return {
        "number": number,
        "title": title,
        "state": "open",
        "url": f"{BASE_URL}/repos/acme/widgets/issues/{number}",
        "html_url": f"https://github.test/acme/widgets/issues/{number}",
        "user": {"login": "octocat"},
        "labels": [{"name": "bug"}],
        "created_at": "2024-01-01T00:00:00Z",
        "updated_at": "2024-01-02T00:00:00Z",
        "comments": 2,
        "body": body,
    }


def client(token=None):
    return GitHubClient(
        Settings(
            github_token=token,
            github_api_base_url=BASE_URL,
            github_timeout_seconds=5,
        )
    )


@pytest.mark.asyncio
async def test_authorization_header_omitted_without_token():
    async with client() as github:
        assert "Authorization" not in github._client.headers


@pytest.mark.asyncio
async def test_authorization_header_present_with_token():
    async with client("secret-token") as github:
        assert github._client.headers["Authorization"] == "Bearer secret-token"


@pytest.mark.asyncio
@respx.mock
async def test_list_repo_issues_returns_normalized_summaries():
    respx.get(f"{BASE_URL}/repos/acme/widgets/issues").mock(
        return_value=httpx.Response(200, json=[issue_payload()])
    )

    async with client() as github:
        issues = await github.list_repo_issues("acme", "widgets", limit=10)

    assert len(issues) == 1
    assert issues[0].number == 1
    assert issues[0].title == "Issue title"
    assert issues[0].author == "octocat"
    assert issues[0].labels == ["bug"]


@pytest.mark.asyncio
@respx.mock
async def test_search_repo_issues_returns_normalized_summaries_for_scoped_query():
    route = respx.get(f"{BASE_URL}/search/issues").mock(
        return_value=httpx.Response(200, json={"items": [issue_payload(2)]})
    )

    async with client() as github:
        issues = await github.search_repo_issues(
            "acme", "widgets", query="auth", state="closed", labels="bug", limit=5
        )

    assert issues[0].number == 2
    request = route.calls.last.request
    assert "repo%3Aacme%2Fwidgets" in str(request.url)
    assert "is%3Aissue" in str(request.url)
    assert "auth" in str(request.url)
    assert "state%3Aclosed" in str(request.url)
    assert "label%3A%22bug%22" in str(request.url)


@pytest.mark.asyncio
async def test_search_repo_issues_rejects_empty_query_before_calling_github():
    async with client() as github:
        with pytest.raises(GitHubValidationError):
            await github.search_repo_issues("acme", "widgets", query=" ")


@pytest.mark.asyncio
async def test_empty_owner_and_repo_are_rejected_before_calling_github():
    async with client() as github:
        with pytest.raises(GitHubValidationError, match="owner"):
            await github.list_repo_issues(" ", "widgets")
        with pytest.raises(GitHubValidationError, match="repo"):
            await github.list_repo_issues("acme", "")


@pytest.mark.asyncio
async def test_invalid_state_is_rejected_before_calling_github():
    async with client() as github:
        with pytest.raises(GitHubValidationError, match="state"):
            await github.list_repo_issues("acme", "widgets", state="pending")


@pytest.mark.asyncio
@respx.mock
async def test_limit_is_clamped_to_fifty():
    route = respx.get(f"{BASE_URL}/repos/acme/widgets/issues").mock(
        return_value=httpx.Response(200, json=[issue_payload()])
    )

    async with client() as github:
        await github.list_repo_issues("acme", "widgets", limit=500)

    assert "per_page=50" in str(route.calls.last.request.url)


@pytest.mark.asyncio
@respx.mock
async def test_non_positive_limit_is_clamped_to_one():
    route = respx.get(f"{BASE_URL}/repos/acme/widgets/issues").mock(
        return_value=httpx.Response(200, json=[issue_payload()])
    )

    async with client() as github:
        await github.list_repo_issues("acme", "widgets", limit=0)

    assert "per_page=1" in str(route.calls.last.request.url)


@pytest.mark.asyncio
@respx.mock
async def test_pull_requests_are_filtered_out():
    respx.get(f"{BASE_URL}/repos/acme/widgets/issues").mock(
        return_value=httpx.Response(
            200,
            json=[
                issue_payload(1),
                {**issue_payload(2), "pull_request": {"url": "pr-url"}},
            ],
        )
    )

    async with client() as github:
        issues = await github.list_repo_issues("acme", "widgets", limit=10)

    assert [issue.number for issue in issues] == [1]


@pytest.mark.asyncio
@respx.mock
async def test_get_issue_returns_normalized_details():
    respx.get(f"{BASE_URL}/repos/acme/widgets/issues/7").mock(
        return_value=httpx.Response(200, json=issue_payload(7, "Details"))
    )

    async with client() as github:
        issue = await github.get_issue("acme", "widgets", 7)

    assert issue.number == 7
    assert issue.title == "Details"
    assert issue.comments == []


@pytest.mark.asyncio
@respx.mock
async def test_comments_are_normalized_and_truncated():
    long_body = "x" * 2_100
    respx.get(f"{BASE_URL}/repos/acme/widgets/issues/7/comments").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "id": 10,
                    "user": {"login": "commenter"},
                    "body": long_body,
                    "created_at": "2024-01-01T00:00:00Z",
                    "updated_at": "2024-01-01T00:00:00Z",
                    "html_url": "https://github.test/comment",
                }
            ],
        )
    )

    async with client() as github:
        comments = await github.list_issue_comments("acme", "widgets", 7)

    assert comments[0].id == 10
    assert comments[0].author == "commenter"
    assert len(comments[0].body) == 2_003
    assert comments[0].body.endswith("...")


@pytest.mark.asyncio
@respx.mock
async def test_long_issue_body_is_truncated():
    long_body = "x" * 2_100
    respx.get(f"{BASE_URL}/repos/acme/widgets/issues/7").mock(
        return_value=httpx.Response(200, json=issue_payload(7, body=long_body))
    )

    async with client() as github:
        issue = await github.get_issue("acme", "widgets", 7)

    assert len(issue.body) == 2_003
    assert issue.body.endswith("...")


@pytest.mark.asyncio
@respx.mock
async def test_rate_limit_headers_are_recorded():
    respx.get(f"{BASE_URL}/repos/acme/widgets/issues").mock(
        return_value=httpx.Response(
            200,
            json=[issue_payload()],
            headers={
                "x-ratelimit-limit": "60",
                "x-ratelimit-remaining": "7",
                "x-ratelimit-reset": "123",
            },
        )
    )

    async with client() as github:
        await github.list_repo_issues("acme", "widgets")

    assert github.last_rate_limit is not None
    assert github.last_rate_limit.limit == 60
    assert github.last_rate_limit.remaining == 7
    assert github.last_rate_limit.reset == "123"


@pytest.mark.asyncio
@respx.mock
async def test_404_handling():
    respx.get(f"{BASE_URL}/repos/acme/widgets/issues").mock(
        return_value=httpx.Response(404, json={"message": "Not Found"})
    )

    async with client() as github:
        with pytest.raises(GitHubNotFoundError):
            await github.list_repo_issues("acme", "widgets")


@pytest.mark.asyncio
@respx.mock
async def test_401_handling():
    respx.get(f"{BASE_URL}/repos/acme/widgets/issues").mock(
        return_value=httpx.Response(401, json={"message": "Bad credentials"})
    )

    async with client() as github:
        with pytest.raises(GitHubAuthError):
            await github.list_repo_issues("acme", "widgets")


@pytest.mark.asyncio
@respx.mock
async def test_403_rate_limit_handling():
    respx.get(f"{BASE_URL}/repos/acme/widgets/issues").mock(
        return_value=httpx.Response(
            403,
            json={"message": "API rate limit exceeded"},
            headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "123"},
        )
    )

    async with client() as github:
        with pytest.raises(GitHubRateLimitError) as exc_info:
            await github.list_repo_issues("acme", "widgets")

    assert exc_info.value.reset_at == "123"
    assert "Rate limit resets at Unix timestamp 123" in str(exc_info.value)


@pytest.mark.asyncio
@respx.mock
async def test_secret_values_are_redacted_from_error_messages():
    respx.get(f"{BASE_URL}/repos/acme/widgets/issues").mock(
        return_value=httpx.Response(
            500,
            json={"message": "Server saw token ghp_secret123 and Bearer github_pat_abc"},
        )
    )

    async with client() as github:
        with pytest.raises(GitHubServerError) as exc_info:
            await github.list_repo_issues("acme", "widgets")

    message = str(exc_info.value)
    assert "ghp_secret123" not in message
    assert "github_pat_abc" not in message
    assert "[REDACTED]" in message


@pytest.mark.asyncio
@respx.mock
async def test_429_handling():
    respx.get(f"{BASE_URL}/repos/acme/widgets/issues").mock(
        return_value=httpx.Response(429, json={"message": "Too Many Requests"})
    )

    async with client() as github:
        with pytest.raises(GitHubRateLimitError):
            await github.list_repo_issues("acme", "widgets")


@pytest.mark.asyncio
@respx.mock
async def test_timeout_handling():
    respx.get(f"{BASE_URL}/repos/acme/widgets/issues").mock(
        side_effect=httpx.ReadTimeout("timeout")
    )

    async with client() as github:
        with pytest.raises(GitHubClientError):
            await github.list_repo_issues("acme", "widgets")


@pytest.mark.asyncio
@respx.mock
async def test_5xx_handling():
    respx.get(f"{BASE_URL}/repos/acme/widgets/issues").mock(
        return_value=httpx.Response(500, json={"message": "Server Error"})
    )

    async with client() as github:
        with pytest.raises(GitHubServerError):
            await github.list_repo_issues("acme", "widgets")
