# GitHub Issues MCP Server

This project builds a read-only MCP server for GitHub repository issues. It wraps
the GitHub REST API and exposes three tools:

- `list_repo_issues`: list issues for a repository with optional `state`,
  `labels`, and `limit` filters.
- `search_repo_issues`: search issues within one repository by keyword with
  optional `state`, `labels`, and `limit` filters.
- `get_issue_details`: fetch one issue by number, optionally including recent
  comments.

The server does not create, edit, close, label, or delete GitHub issues.
It is read-only by design.

## Setup

Install dependencies with `uv`:

```bash
uv sync
```

Copy `.env.example` if you want local environment configuration. `GITHUB_TOKEN`
is optional for public repositories but recommended for higher GitHub API rate
limits.

```bash
GITHUB_TOKEN=
GITHUB_API_BASE_URL=https://api.github.com
GITHUB_TIMEOUT_SECONDS=10
MCP_HTTP_HOST=127.0.0.1
MCP_HTTP_PORT=8000
MCP_SERVER_URL=http://127.0.0.1:8000/mcp
ALLOWED_ORIGINS=http://127.0.0.1,http://localhost
MCP_AUTH_ENABLED=false
MCP_AUTH_ISSUER=http://127.0.0.1:8000
MCP_AUTH_AUDIENCE=http://127.0.0.1:8000/mcp
MCP_AUTH_JWKS_URL=
MCP_AUTH_HS256_SECRET=dev-only-change-me
MCP_AUTH_REQUIRED_SCOPE=github-issues:read
```

## Local STDIO Server

Run the STDIO MCP server from the repository root:

```bash
python -m week3.server.main_stdio
```

The STDIO server does not use `print()` and logs to stderr so stdout remains
reserved for MCP JSON-RPC messages.

Claude Desktop-style configuration:

```json
{
  "mcpServers": {
    "github-issues": {
      "command": "python",
      "args": ["-m", "week3.server.main_stdio"],
      "env": {
        "GITHUB_TOKEN": "your_github_token_here"
      }
    }
  }
}
```

## Local Streamable HTTP Server

Run the local Streamable HTTP MCP server from the repository root:

```bash
python -m week3.server.main_http
```

By default, the server binds to `127.0.0.1:8000` and exposes the MCP endpoint
at:

```text
http://127.0.0.1:8000/mcp
```

For browser-based MCP clients, local Origin headers are restricted by
`ALLOWED_ORIGINS`. The default allows `http://127.0.0.1` and
`http://localhost`, including local development ports.

## HTTP Authentication

HTTP authentication is disabled by default for local development. Enable it
with `MCP_AUTH_ENABLED=true` to require `Authorization: Bearer <token>` on
`/mcp`. Local STDIO mode is not affected.

Development mode validates HS256 JWTs with `MCP_AUTH_HS256_SECRET`.
The Python HTTP server can also validate JWTs from `MCP_AUTH_JWKS_URL` when
that variable is set. The Cloudflare Worker deployment validates HS256 JWTs
using `MCP_AUTH_HS256_SECRET` stored as a Worker secret. In all modes the token
must include:

- `iss` matching `MCP_AUTH_ISSUER`
- `aud` matching `MCP_AUTH_AUDIENCE`
- a valid future `exp`
- `scope` containing `MCP_AUTH_REQUIRED_SCOPE`

The inbound MCP bearer token is only used to authorize the MCP request. GitHub
API calls continue to use `GITHUB_TOKEN` separately and never receive the MCP
client's bearer token.

Start an authenticated local HTTP server:

```bash
MCP_AUTH_ENABLED=true \
MCP_AUTH_HS256_SECRET=dev-only-change-me \
MCP_AUTH_AUDIENCE=http://127.0.0.1:8000/mcp \
MCP_SERVER_URL=http://127.0.0.1:8000/mcp \
python -m week3.server.main_http
```

Generate a dev-only JWT:

```bash
python - <<'PY'
import time
import jwt

secret = "dev-only-change-me"
now = int(time.time())
token = jwt.encode(
    {
        "iss": "http://127.0.0.1:8000",
        "aud": "http://127.0.0.1:8000/mcp",
        "iat": now,
        "exp": now + 3600,
        "scope": "github-issues:read",
        "sub": "local-dev-user",
    },
    secret,
    algorithm="HS256",
)
print(token)
PY
```

Unauthenticated requests return `401 Unauthorized` with a `WWW-Authenticate`
header. A valid token with the required scope can be supplied to MCP Inspector
as:

```text
Authorization: Bearer <dev-token>
```

Protected resource metadata is available at:

```text
http://127.0.0.1:8000/.well-known/oauth-protected-resource
```

## Remote Cloudflare Worker Deployment

A TypeScript/JavaScript Cloudflare Worker mirrors the Python local HTTP
implementation at the edge. It exposes the same three tools and `/mcp`
endpoint.

The Worker calls the GitHub REST API with the platform `fetch` API. It does
not use Python, httpx, FastMCP, or Starlette. Python STDIO and local HTTP
remain the primary local development paths.

### Setup

```bash
cd week3/worker
npm install
```

### Configure environment

```bash
npx wrangler secret put GITHUB_TOKEN
# Paste your GitHub personal access token (optional but recommended).

npx wrangler secret put MCP_AUTH_HS256_SECRET
# Paste a strong MCP bearer-token signing secret.

# Set environment variables via wrangler.jsonc or:
# npx wrangler var put GITHUB_API_BASE_URL https://api.github.com
```

The checked-in `wrangler.jsonc` enables MCP auth for the deployed Worker and
sets:

```text
MCP_AUTH_ENABLED=true
MCP_SERVER_URL=https://github-issues-mcp.jaywink-max.workers.dev/mcp
MCP_AUTH_ISSUER=https://github-issues-mcp.jaywink-max.workers.dev
MCP_AUTH_AUDIENCE=https://github-issues-mcp.jaywink-max.workers.dev/mcp
MCP_AUTH_REQUIRED_SCOPE=github-issues:read
```

Generate a remote dev token by using the same issuer and audience, plus the
secret stored in `MCP_AUTH_HS256_SECRET`. Do not commit the secret.

### Local development

```bash
cd week3/worker
npx wrangler dev
```

The Worker listens at `http://localhost:8787`. The MCP endpoint is at:

```text
http://localhost:8787/mcp
```

### Deploy

```bash
cd week3/worker
npx wrangler deploy
```

The deployed MCP URL is:

```text
https://github-issues-mcp.jaywink-max.workers.dev/mcp
```

### Verify with MCP Inspector

After deployment (or during local dev), start Inspector:

```bash
npx -y @modelcontextprotocol/inspector
```

Connect to the deployed Worker URL (or `http://localhost:8787/mcp` for local):

```text
https://github-issues-mcp.jaywink-max.workers.dev/mcp
```

Provide an HTTP header:

```text
Authorization: Bearer <token>
```

Confirm tools:
- `list_repo_issues`
- `search_repo_issues`
- `get_issue_details`

### Limitations

- The Worker is stateless; each request creates a new session. Session IDs are
  regenerated on each `initialize` call.
- Cloudflare Workers have a 30-second CPU wall-clock limit per request (10 ms
  on the free plan). GitHub API requests that time out or exceed this limit
  will return errors.
- The Worker does not use Durable Objects, so there is no persistent session
  state across requests.

## MCP Inspector

For STDIO, run:

```bash
npx -y @modelcontextprotocol/inspector python -m week3.server.main_stdio
```

For the local Streamable HTTP server, start the HTTP server first:

```bash
python -m week3.server.main_http
```

Then run Inspector:

```bash
npx -y @modelcontextprotocol/inspector
```

Connect Inspector to:

```text
http://127.0.0.1:8000/mcp
```

Confirm the tool list contains:

- `list_repo_issues`
- `search_repo_issues`
- `get_issue_details`

Example `list_repo_issues` input:

```json
{
  "owner": "modelcontextprotocol",
  "repo": "python-sdk",
  "state": "open",
  "limit": 3
}
```

Example `search_repo_issues` input:

```json
{
  "owner": "modelcontextprotocol",
  "repo": "python-sdk",
  "query": "auth",
  "state": "open",
  "limit": 3
}
```

Use an issue number returned by either call for `get_issue_details`.

## Tool Reference

All tools return JSON with `ok`, `metadata`, and either issue data or an
`error` object. Metadata includes `owner`, `repo`, `filters`, `count`, and
GitHub rate-limit fields when GitHub sends them. `limit` and `max_comments` are
clamped to 1-50. Issue and comment bodies are truncated to keep responses
compact.

### `list_repo_issues`

Lists issues for one repository. Pull requests are filtered out.

Input:

```json
{
  "owner": "modelcontextprotocol",
  "repo": "python-sdk",
  "state": "open",
  "labels": "bug,auth",
  "limit": 3
}
```

Output shape:

```json
{
  "ok": true,
  "metadata": {
    "owner": "modelcontextprotocol",
    "repo": "python-sdk",
    "filters": {"state": "open", "labels": "bug,auth", "limit": 3},
    "count": 1,
    "rate_limit_remaining": 57,
    "rate_limit_reset": "1710000000"
  },
  "issues": [
    {
      "number": 123,
      "title": "Example issue",
      "state": "open",
      "html_url": "https://github.com/modelcontextprotocol/python-sdk/issues/123",
      "author": "octocat",
      "labels": ["bug"],
      "comments_count": 2,
      "body": "Truncated body text when needed..."
    }
  ]
}
```

### `search_repo_issues`

Searches issues in one repository by keyword.

Input:

```json
{
  "owner": "modelcontextprotocol",
  "repo": "python-sdk",
  "query": "auth",
  "state": "all",
  "limit": 5
}
```

Empty-result output includes a message:

```json
{
  "ok": true,
  "metadata": {
    "owner": "modelcontextprotocol",
    "repo": "python-sdk",
    "filters": {"state": "all", "labels": null, "limit": 5},
    "query": "auth",
    "count": 0
  },
  "issues": [],
  "message": "No matching issues found."
}
```

### `get_issue_details`

Fetches one issue by number and can include recent comments.

Input:

```json
{
  "owner": "modelcontextprotocol",
  "repo": "python-sdk",
  "issue_number": 123,
  "include_comments": true,
  "max_comments": 3
}
```

Error output shape:

```json
{
  "ok": false,
  "error": {
    "type": "validation_error",
    "message": "issue_number must be greater than 0",
    "details": {}
  }
}
```

## Troubleshooting

- Missing token: public repositories still work without `GITHUB_TOKEN`, but
  GitHub applies lower anonymous rate limits.
- Private repository 404/403: set `GITHUB_TOKEN` to a token that can read the
  repository. The server never returns tokens or Authorization headers.
- Rate limit: rate-limit responses return `github_rate_limit_error` and include
  `rate_limit_reset` when GitHub provides it. Low remaining quota is surfaced as
  a metadata warning.
- STDIO logging: do not write logs or debug `print()` output to stdout. STDIO
  stdout is reserved for MCP JSON-RPC messages; use stderr for logs.

## Tests

Run the full local suite:

```bash
python -m pytest week3/tests -q
```

Run the static import check:

```bash
python - <<'PY'
import week3.server.config
import week3.server.github_client
import week3.server.tools
import week3.server.main_stdio
print("imports ok")
PY
```

Phase-specific tool tests can still be run with:

```bash
python -m pytest week3/tests/test_tools.py -q
```

Run the local HTTP server phase tests with:

```bash
python -m pytest week3/tests/test_http_server.py week3/tests/test_tools.py -q
```

Run the authenticated HTTP phase tests with:

```bash
python -m pytest week3/tests/test_auth.py week3/tests/test_http_server.py -q
```

The HTTP tests focus on importability, `/mcp` routing, shared tool
registration, config parsing, and local transport security settings. Live
Streamable HTTP JSON-RPC behavior is best verified with MCP Inspector because
the SDK keeps streaming request sessions open during some direct in-process
test-client calls.

## Evaluation Checklist

- Implements all three required tools: `list_repo_issues`,
  `search_repo_issues`, and `get_issue_details`.
- Uses real GitHub REST API endpoints for repository issues, issue details,
  issue comments, and issue search.
- Has typed tool parameters and schemas for STDIO, Python HTTP, and Worker
  transports.
- Handles GitHub HTTP failures, timeouts, empty results, and rate limits with
  structured tool responses.
- Has clear setup instructions using `uv`.
- Has local STDIO run instructions.
- Has local and remote Streamable HTTP run/deploy instructions.
- Has authentication instructions for local Python HTTP and deployed Worker
  HTTP.
- Avoids stdout logging in STDIO mode.
- Keeps GitHub tokens and inbound MCP bearer tokens out of tool output.
