import pytest

from week3.server.errors import GitHubNotFoundError, GitHubValidationError
from week3.server.github_client import RateLimitInfo
from week3.server.main_stdio import create_mcp_server
from week3.server.schemas import IssueComment, IssueDetails, IssueSummary
from week3.server import tools


class FakeGitHubClient:
    def __init__(self):
        self.last_rate_limit = RateLimitInfo(limit=60, remaining=7, reset="123")

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc_info):
        return None

    async def list_repo_issues(self, owner, repo, state="open", labels=None, limit=10):
        if owner == "missing":
            raise GitHubNotFoundError("Repository not found")
        if owner == "secret":
            raise GitHubNotFoundError("Repository not found for token ghp_secret123")
        if not owner.strip():
            raise GitHubValidationError("owner must not be empty")
        if state not in {"open", "closed", "all"}:
            raise GitHubValidationError("state must be one of: open, closed, all")
        return [
            IssueSummary(
                number=1,
                title="First issue",
                state=state,
                url="https://api.github.test/repos/acme/widgets/issues/1",
                html_url="https://github.test/acme/widgets/issues/1",
                author="octocat",
                labels=["bug"],
                comments_count=0,
                body="Short body",
            )
        ]

    async def search_repo_issues(
        self, owner, repo, query, state="open", labels=None, limit=10
    ):
        if not query.strip():
            raise GitHubValidationError("query must not be empty")
        return [
            IssueSummary(
                number=2,
                title="Auth issue",
                state=state,
                url="https://api.github.test/repos/acme/widgets/issues/2",
                html_url="https://github.test/acme/widgets/issues/2",
                author="octocat",
                labels=["auth"],
                comments_count=1,
                body=None,
            )
        ]

    async def get_issue(self, owner, repo, issue_number):
        if issue_number <= 0:
            raise GitHubValidationError("issue_number must be greater than 0")
        return IssueDetails(
            number=issue_number,
            title="Issue details",
            state="open",
            url=f"https://api.github.test/repos/acme/widgets/issues/{issue_number}",
            html_url=f"https://github.test/acme/widgets/issues/{issue_number}",
            author="octocat",
            labels=["bug"],
            comments_count=1,
            body="Detailed body",
        )

    async def list_issue_comments(self, owner, repo, issue_number, limit=10):
        return [
            IssueComment(
                id=100,
                author="commenter",
                body="Comment body",
                html_url="https://github.test/comment",
            )
        ]


@pytest.fixture(autouse=True)
def fake_github_client(monkeypatch):
    monkeypatch.setattr(tools, "GitHubClient", FakeGitHubClient)


@pytest.mark.asyncio
async def test_successful_list_output():
    result = await tools.list_repo_issues_tool("acme", "widgets", limit=3)

    assert result["ok"] is True
    assert result["metadata"]["owner"] == "acme"
    assert result["metadata"]["count"] == 1
    assert result["metadata"]["rate_limit_remaining"] == 7
    assert result["metadata"]["rate_limit_reset"] == "123"
    assert result["metadata"]["warning"] == "GitHub API rate limit is low."
    assert result["issues"][0]["number"] == 1


@pytest.mark.asyncio
async def test_successful_search_output():
    result = await tools.search_repo_issues_tool(
        "acme", "widgets", query="auth", state="open", limit=3
    )

    assert result["ok"] is True
    assert result["metadata"]["query"] == "auth"
    assert result["metadata"]["count"] == 1
    assert result["issues"][0]["title"] == "Auth issue"


@pytest.mark.asyncio
async def test_limit_metadata_is_clamped():
    result = await tools.list_repo_issues_tool("acme", "widgets", limit=500)

    assert result["ok"] is True
    assert result["metadata"]["filters"]["limit"] == 50


@pytest.mark.asyncio
async def test_empty_search_query_becomes_friendly_tool_error():
    result = await tools.search_repo_issues_tool("acme", "widgets", query=" ")

    assert result["ok"] is False
    assert result["error"]["type"] == "validation_error"
    assert "query must not be empty" in result["error"]["message"]


@pytest.mark.asyncio
async def test_empty_owner_becomes_friendly_tool_error():
    result = await tools.list_repo_issues_tool(" ", "widgets")

    assert result["ok"] is False
    assert result["error"]["type"] == "validation_error"
    assert "owner must not be empty" in result["error"]["message"]


@pytest.mark.asyncio
async def test_invalid_state_becomes_friendly_tool_error():
    result = await tools.list_repo_issues_tool("acme", "widgets", state="pending")

    assert result["ok"] is False
    assert result["error"]["type"] == "validation_error"
    assert "state must be one of" in result["error"]["message"]


@pytest.mark.asyncio
async def test_successful_issue_detail_output_with_comments():
    result = await tools.get_issue_details_tool(
        "acme", "widgets", issue_number=7, include_comments=True, max_comments=3
    )

    assert result["ok"] is True
    assert result["metadata"]["comment_count"] == 1
    assert result["metadata"]["filters"]["max_comments"] == 3
    assert result["issue"]["number"] == 7
    assert result["issue"]["comments"][0]["body"] == "Comment body"


@pytest.mark.asyncio
async def test_max_comments_metadata_is_clamped():
    result = await tools.get_issue_details_tool(
        "acme", "widgets", issue_number=7, include_comments=True, max_comments=500
    )

    assert result["ok"] is True
    assert result["metadata"]["max_comments"] == 50
    assert result["metadata"]["filters"]["max_comments"] == 50


@pytest.mark.asyncio
async def test_missing_or_invalid_inputs_become_friendly_tool_errors():
    result = await tools.get_issue_details_tool("acme", "widgets", issue_number=0)

    assert result["ok"] is False
    assert result["error"]["type"] == "validation_error"


@pytest.mark.asyncio
async def test_api_exceptions_become_friendly_tool_errors():
    result = await tools.list_repo_issues_tool("missing", "widgets")

    assert result["ok"] is False
    assert result["error"]["type"] == "github_not_found_error"
    assert "Repository not found" in result["error"]["message"]


@pytest.mark.asyncio
async def test_tool_errors_redact_secret_values():
    result = await tools.list_repo_issues_tool("secret", "widgets")

    assert result["ok"] is False
    assert "ghp_secret123" not in result["error"]["message"]
    assert "[REDACTED]" in result["error"]["message"]


@pytest.mark.asyncio
async def test_stdio_server_registers_exact_required_tools():
    mcp = create_mcp_server()
    registered_tools = await mcp.list_tools()

    assert {tool.name for tool in registered_tools} == {
        "list_repo_issues",
        "search_repo_issues",
        "get_issue_details",
    }
