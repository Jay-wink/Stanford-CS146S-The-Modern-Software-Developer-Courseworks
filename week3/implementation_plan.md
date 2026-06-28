# Implementation Plan

## Project Description

Build a read-only **GitHub Issues MCP Server** under `week3/`.

The server should expose GitHub repository issue data to MCP-aware clients. The project must start with a **local STDIO MCP server**, then add a **remote Streamable HTTP MCP server**, and finally add **authentication for the remote server**.

The implementation should wrap the GitHub REST API and expose these three required MCP tools:

1. `list_repo_issues`
   - Lists issues for a GitHub repository.
   - Supports filters such as state, labels, and result limit.

2. `get_issue_details`
   - Fetches one issue by issue number.
   - Optionally includes recent comments.

3. `search_repo_issues`
   - Searches issues in one repository by keyword.
   - Supports filters such as state, labels, and result limit.
   - Useful for user requests such as “find issues related to auth”.

The implementation should be read-only. Do not create, edit, close, label, or delete GitHub issues in this project.

Important constraints:

- Use Python.
- Use the official MCP Python SDK / FastMCP where practical.
- Keep GitHub API logic separate from MCP tool registration.
- Keep local STDIO transport safe by never logging to stdout.
- Use stderr or structured logging for logs.
- Load `GITHUB_TOKEN` from the environment if present.
- Do not return tokens, headers, or secrets in tool output.
- Implement reliable handling for timeouts, HTTP failures, empty results, and GitHub rate-limit responses.
- Every phase must include runnable verification steps.

Suggested final folder structure:

```text
week3/
  README.md
  pyproject.toml
  .env.example
  server/
    __init__.py
    config.py
    errors.py
    github_client.py
    schemas.py
    tools.py
    main_stdio.py
    main_http.py
    auth.py
  tests/
    test_config.py
    test_github_client.py
    test_tools.py
    test_auth.py
```

Recommended dependencies:

```text
mcp
httpx
pydantic
python-dotenv
pytest
pytest-asyncio
respx
PyJWT
cryptography
```

Use `uv`, `pip`, or the existing project dependency manager. Prefer one clear setup path in the README.

---

## Phases

### Phase 1 Status

Status: Completed

Files changed:

- `week3/pyproject.toml`
- `week3/.env.example`
- `week3/.gitignore`
- `week3/__init__.py`
- `week3/server/__init__.py`
- `week3/server/config.py`
- `week3/server/errors.py`
- `week3/server/schemas.py`
- `week3/server/github_client.py`
- `week3/tests/test_config.py`
- `week3/tests/test_github_client.py`
- `week3/uv.lock`

Verification:

- `python -m pytest week3/tests/test_config.py week3/tests/test_github_client.py -q` passed with 15 tests.
- Manual smoke test for `list_repo_issues` and `search_repo_issues` passed against the public GitHub API after network approval.
- Invalid input case passed: empty `search_repo_issues` query returns `GitHubValidationError` before a GitHub request.
- MCP Inspector was not applicable for Phase 1 because no MCP server existed yet.

Important notes:

- `uv` was installed and used for dependency management.
- The project virtual environment was recreated with Python 3.12.13 for MCP compatibility work in Phase 2.
- `GITHUB_TOKEN` remains optional and is not emitted in output.

### Phase 2 Status

Status: Completed

Files changed:

- `week3/server/tools.py`
- `week3/server/main_stdio.py`
- `week3/tests/test_tools.py`
- `week3/README.md`

Verification:

- `python -m pytest week3/tests/test_tools.py -q` passed with 7 tests.
- Manual STDIO smoke test passed: `python -m week3.server.main_stdio` starts and waits for MCP input without startup logs on stdout.
- MCP Inspector listed exactly `list_repo_issues`, `search_repo_issues`, and `get_issue_details`.
- MCP Inspector valid tool call passed: `list_repo_issues` returned a real public GitHub issue after network approval.
- MCP Inspector invalid input case passed: `get_issue_details` with `issue_number=0` returned a friendly `validation_error` without a traceback.

Important notes:

- The `npx @modelcontextprotocol/inspector --cli` wrapper did not pass method flags cleanly in this environment, so verification used the Inspector CLI bundle installed by `npx` directly with `PYTHONPATH` set to the assignment root.
- A sandboxed valid GitHub tool call failed without network access, then passed when rerun with approval.
- The STDIO server keeps stdout reserved for MCP JSON-RPC messages and sends logs to stderr.

### Phase 3 Status

Status: Completed

Files changed:

- `week3/server/github_client.py`
- `week3/server/tools.py`
- `week3/README.md`
- `week3/tests/test_github_client.py`
- `week3/tests/test_tools.py`

Verification:

- `python -m pytest week3/tests -q` failed initially because `python` was not on this shell's default `PATH`.
- `PATH=week3/.venv/bin:$PATH python -m pytest week3/tests -q` passed with 34 tests.
- Static import check passed and printed `imports ok`.
- Manual MCP Inspector smoke test passed: `npx -y @modelcontextprotocol/inspector python -m week3.server.main_stdio` started the Inspector UI/proxy successfully and was then stopped.
- MCP Inspector listed exactly `list_repo_issues`, `search_repo_issues`, and `get_issue_details`.
- MCP Inspector valid tool call passed: `list_repo_issues` for `modelcontextprotocol/python-sdk` returned an `ok: true` structured response with metadata and rate-limit fields.
- MCP Inspector invalid input case passed: `get_issue_details` with `issue_number=0` returned a friendly `validation_error` with `isError: true` and no traceback.

Important notes:

- `limit` and `max_comments` are now clamped to 1-50 instead of returning validation errors for out-of-range values.
- Tool output metadata now includes `owner`, `repo`, `filters`, `count`, search `query` when applicable, and GitHub rate-limit fields when available.
- Low remaining GitHub API quota is surfaced as a metadata warning, and rate-limit errors include `rate_limit_reset` when GitHub provides it.
- Error messages redact token-like values and do not include Authorization headers, raw exception objects, or secrets.
- The README now includes an evaluator-ready tool reference, example inputs and outputs, troubleshooting notes, and an explicit read-only note.
- In this environment, Inspector CLI method calls worked reliably when invoked through `wsl.exe` with the target command before method flags; the generic wrapper can still be sensitive to argument ordering.

### Phase 4 Status

Status: Completed

Files changed:

- `week3/.env.example`
- `week3/.gitignore`
- `week3/server/config.py`
- `week3/server/main_http.py`
- `week3/tests/test_http_server.py`
- `week3/README.md`

Verification:

- `week3/.venv/bin/python3 -m pytest week3/tests/test_http_server.py week3/tests/test_tools.py -q` passed with 17 tests.
- Manual Streamable HTTP smoke test passed: `GITHUB_API_BASE_URL=http://127.0.0.1:9001 week3/.venv/bin/python3 -m week3.server.main_http` exposed the MCP endpoint at `http://127.0.0.1:8000/mcp`.
- Direct HTTP smoke checks passed: `GET /mcp` returned a controlled `400 Bad Request` for missing session ID, malformed JSON returned a JSON-RPC parse error, and an invalid `Origin` header returned `403 Forbidden`.
- MCP Inspector listed exactly `list_repo_issues`, `search_repo_issues`, and `get_issue_details` over Streamable HTTP.
- MCP Inspector valid tool call passed against a local mock GitHub API: `list_repo_issues` returned `ok: true` with one mocked issue and rate-limit metadata.
- MCP Inspector invalid input case passed: `get_issue_details` with `issue_number=0` returned a structured `validation_error`.

Important notes:

- Use `week3/.venv/bin/python3` for tests and server commands in this environment because bare `python` is not on the default `PATH`.
- A sandboxed HTTP server start could not bind to `127.0.0.1:8000`; rerunning with approval/escalation allowed the local server to bind and all HTTP checks passed.
- The public GitHub API was rate-limited during one valid Inspector call, so deterministic valid-tool verification used a local mock GitHub API via `GITHUB_API_BASE_URL=http://127.0.0.1:9001`.
- The original Windows-backed `npx` from `/mnt/c/Program Files/nodejs` printed correct Inspector output but crashed during shutdown with a Node/libuv assertion. Linux Node.js was installed locally under `week3/.tools/node`, symlinked through `/home/jay/.local/bin`, and plain `npx` now runs the Inspector command cleanly with exit code 0.
- `week3/.gitignore` now excludes `.tools/` and `.npm-cache/` so the local Linux Node runtime and npm cache are not tracked.
- Automated HTTP tests focus on importability, `/mcp` routing, shared tool registration, config parsing, and transport security settings; live JSON-RPC behavior is verified manually with `curl` and MCP Inspector because direct SDK `TestClient` calls can leave Streamable HTTP sessions open.


---

### Phase 5 Status

Status: Completed

Files changed:

- `week3/worker/wrangler.jsonc`
- `week3/worker/package.json`
- `week3/worker/package-lock.json`
- `week3/worker/tsconfig.json`
- `week3/worker/src/index.ts`
- `week3/worker/src/tools.ts`
- `week3/worker/src/github.ts`
- `week3/.gitignore`
- `week3/README.md`

Verification:

- `PATH=week3/.venv/bin:$PATH python -m pytest week3/tests -q` passed with 39 tests.
- `cd week3/worker && npm install` passed with 0 vulnerabilities.
- `cd week3/worker && npx tsc --noEmit` passed after adding `typescript` as a dev dependency and exporting `ToolResult` from `tools.ts`.
- `cd week3/worker && npx wrangler deploy` passed. The deployed MCP URL is `https://github-issues-mcp.jaywink-max.workers.dev/mcp`.
- Raw deployed endpoint checks passed with `curl` through the local proxy. `POST /mcp` `initialize` returned protocol metadata and `Mcp-Session-Id`.
- `tools/list` on the deployed Worker returned exactly `list_repo_issues`, `search_repo_issues`, and `get_issue_details`.
- Valid deployed tool calls passed: `list_repo_issues`, `search_repo_issues`, and `get_issue_details` returned real public GitHub issue data.
- Invalid input cases passed: `get_issue_details` with `issue_number=0` and `search_repo_issues` with an empty query returned structured `validation_error` responses with `isError: true` and no traceback.
- Malformed JSON passed: deployed `POST /mcp` returned a JSON-RPC parse error with code `-32700`.
- MCP Inspector browser compatibility was debugged and fixed. Browser-style `OPTIONS` preflight requests now pass for MCP headers including `content-type`, `mcp-session-id`, `mcp-protocol-version`, and `last-event-id`.
- Browser-style `GET /mcp` now returns a valid idle `text/event-stream` response for clients that open an SSE channel before or after initialization.
- SDK-style request flow passed via deployed HTTP checks: `initialize`, `notifications/initialized`, optional `GET` SSE, and `tools/list`.

Important notes:

- Fly.io was not used because it requires a credit card for deployment.
- The existing Python local STDIO and local HTTP servers were not modified in this phase.
- Remote deployment uses a separate Cloudflare Worker written in TypeScript because Cloudflare Workers do not natively run Python web frameworks such as FastMCP, Starlette, or httpx.
- The Worker implements minimal Streamable HTTP JSON-RPC handling directly and exposes the same `/mcp` endpoint and three tools as the Python implementation.
- The Worker uses the Cloudflare `fetch` API to call GitHub REST endpoints and keeps the project read-only.
- Browser connection initially failed because curl does not send browser CORS preflight requests. The Worker now reflects requested CORS headers and exposes `Mcp-Session-Id` and `MCP-Protocol-Version` for browser clients.
- `GET /mcp` initially returned a controlled HTTP error, but browser MCP clients may open `GET /mcp` as an SSE channel. It now returns an idle SSE stream with heartbeat comments.
- `GITHUB_TOKEN` remains optional and was not required for the verified public GitHub API calls. It can be added later with `wrangler secret put GITHUB_TOKEN` for higher GitHub API limits.
- Phase 5 leaves the deployed Worker unauthenticated for testing. Phase 6 must protect the remote HTTP endpoint with authentication before treating it as a final public deployment.

---

### Phase 6 Status

Status: Completed

Files changed:

- `week3/pyproject.toml`
- `week3/uv.lock`
- `week3/server/auth.py`
- `week3/server/config.py`
- `week3/server/main_http.py`
- `week3/tests/test_auth.py`
- `week3/tests/test_http_server.py`
- `week3/.env.example`
- `week3/README.md`
- `week3/implementation_plan.md`

Verification:

- `python -m pytest week3/tests/test_auth.py week3/tests/test_http_server.py -q` passed with 15 tests.
- The exact pytest command initially failed because this shell had no `python` executable. A user-local `/home/jay/.local/bin/python` wrapper was added to invoke `week3/.venv/bin/python3`, then the exact command passed.
- The exact authenticated server command from this phase failed to bind to `127.0.0.1:8000` because the environment reports that port as already in use even though `ss`, `netstat`, and `lsof` show no Linux listener. Functional manual verification used `MCP_HTTP_PORT=8010` with matching `MCP_SERVER_URL` and `MCP_AUTH_AUDIENCE`.
- Manual unauthenticated HTTP smoke test passed on `http://127.0.0.1:8010/mcp`: returned `401 Unauthorized` with a `WWW-Authenticate: Bearer ...` header and no MCP transport handling.
- Manual protected-resource metadata smoke test passed on `http://127.0.0.1:8010/.well-known/oauth-protected-resource`: returned `200 OK` with `resource`, `authorization_servers`, `bearer_methods_supported`, and `scopes_supported`.
- Manual authenticated MCP initialize request passed with a generated HS256 dev JWT and returned protocol metadata plus an `Mcp-Session-Id`.
- MCP Inspector verified authenticated Streamable HTTP tool discovery using the cached Inspector CLI bundle directly through `node`; `tools/list` returned exactly `list_repo_issues`, `search_repo_issues`, and `get_issue_details`.
- MCP Inspector valid tool call passed against a local mock GitHub API at `http://127.0.0.1:9001`: `list_repo_issues` returned `ok: true` with one mocked issue and rate-limit metadata.
- MCP Inspector invalid input case passed: `get_issue_details` with `issue_number=0` returned a structured `validation_error` and no traceback.

Important notes:

- `main_http.py` now runs the authenticated Starlette app with `uvicorn` instead of calling `FastMCP.run()` directly; this is required so the auth middleware and protected-resource metadata route are active in the real server process.
- `MCP_AUTH_ENABLED=false` remains the default, so local development and STDIO behavior are unchanged unless HTTP auth is explicitly enabled.
- HS256 dev-token validation and JWKS URL validation are both supported. The inbound MCP bearer token is validated only for MCP access and is not passed to GitHub; `GITHUB_TOKEN` remains the separate upstream token.
- Public GitHub API validation was rate-limited from this environment, so the successful Inspector tool call used a deterministic local mock GitHub API.
- The phase's dev secret `dev-only-change-me` triggers PyJWT `InsecureKeyLengthWarning` during tests and token generation. This is expected for the documented dev-only secret; production deployments should use JWKS or a stronger secret.

---

### Phase 7 Status

Status: Completed

Files changed:

- `week3/worker/src/index.ts`
- `week3/worker/src/github.ts`
- `week3/worker/wrangler.jsonc`
- `week3/README.md`
- `week3/implementation_plan.md`

Verification:

- `python -m pytest week3/tests -q` passed with 49 tests. The first sandboxed run failed before collection because pytest could not create temp files in the read-only sandbox; the same exact command passed after rerunning with writable-temp escalation.
- `npx -y @modelcontextprotocol/inspector python -m week3.server.main_stdio` was started for STDIO verification but produced no wrapper startup output in this environment before it was stopped. Noninteractive verification used the cached Inspector CLI bundle directly.
- STDIO Inspector `tools/list` passed and returned exactly `list_repo_issues`, `search_repo_issues`, and `get_issue_details`.
- STDIO Inspector valid tool call passed against a local mock GitHub API at `http://127.0.0.1:9001`: `list_repo_issues` returned `ok: true` with one mocked issue.
- STDIO Inspector invalid input case passed: `get_issue_details` with `issue_number=0` returned a structured `validation_error`.
- The exact local HTTP command `python -m week3.server.main_http` still could not bind to `127.0.0.1:8000` because this environment reports the port as already in use. Local HTTP verification used `MCP_HTTP_PORT=8010` with matching `MCP_SERVER_URL`.
- Local unauthenticated HTTP Inspector `tools/list` passed on `http://127.0.0.1:8010/mcp`.
- Local unauthenticated HTTP valid tool call passed against the local mock GitHub API: `search_repo_issues` returned `ok: true`.
- Local unauthenticated HTTP invalid input case passed: `get_issue_details` with `issue_number=0` returned `validation_error`.
- Local authenticated HTTP rejected missing bearer tokens with `401 Unauthorized` and a `WWW-Authenticate: Bearer ...` header.
- Local authenticated HTTP protected-resource metadata returned `200 OK` with resource, authorization server, bearer method, and scope metadata.
- Local authenticated HTTP Inspector `tools/list` passed with a valid HS256 bearer token.
- Local authenticated HTTP valid tool call passed against the local mock GitHub API: `get_issue_details` returned `ok: true` with one mocked comment.
- Local authenticated HTTP invalid input case passed: empty `search_repo_issues` query returned a structured `validation_error`.
- `cd week3/worker && npx tsc --noEmit` passed after adding Worker-side auth.
- `cd week3/worker && npx wrangler secret put MCP_AUTH_HS256_SECRET` reported success. The process did not exit cleanly after the success message and was interrupted.
- `cd week3/worker && npx wrangler deploy` uploaded and deployed Worker version `a325a080-fb3b-4863-af20-1c0935859b10`. The process did not exit cleanly after the success message and was interrupted.
- The deployed MCP server URL is `https://github-issues-mcp.jaywink-max.workers.dev/mcp`.
- Deployed remote unauthenticated `initialize` now returns `401 Unauthorized` with `WWW-Authenticate`.
- Deployed remote protected-resource metadata returns `200 OK`.
- Deployed remote authenticated `initialize` returns `200 OK` with protocol metadata and `Mcp-Session-Id`.
- Deployed remote authenticated Inspector `tools/list` passed when run with `NODE_USE_ENV_PROXY=1` in this proxy environment.
- Deployed remote authenticated invalid input case passed: `get_issue_details` with `issue_number=0` returned `validation_error`.
- Deployed remote authenticated valid `list_repo_issues` reached GitHub but returned a structured `github_rate_limit_error` because the Cloudflare egress IP was GitHub-rate-limited.

Important notes:

- Worker authentication now protects the deployed `/mcp` endpoint when `MCP_AUTH_ENABLED=true`. It validates HS256 bearer tokens with issuer, audience, expiration, and required scope checks, and it exposes `/.well-known/oauth-protected-resource`.
- The Worker keeps inbound MCP bearer tokens separate from `GITHUB_TOKEN`; GitHub calls still use only the configured upstream GitHub token.
- The default local Python HTTP port `8000` remains unavailable in this environment, so local manual verification used `8010`.
- The README now includes the final evaluation checklist.

---

## Implementation Notes for Codex

- Complete one phase at a time.
- After each phase, run that phase’s verification commands.
- Do not proceed to the next phase if tests fail.
- Prefer small, readable modules over one large file.
- Keep business logic in `github_client.py` and `tools.py`.
- Keep transport-specific code in `main_stdio.py` and `main_http.py`.
- Keep inbound MCP authentication separate from upstream GitHub authentication.
- Never use the MCP client’s bearer token as the GitHub API token.
- Never log or return secrets.
- When unsure, preserve read-only behavior.

## Final Success Criteria

The project is complete when all of the following are true:

1. `python -m pytest week3/tests -q` passes.
2. `python -m week3.server.main_stdio` runs as a local STDIO MCP server.
3. MCP Inspector can discover and call `list_repo_issues`, `search_repo_issues`, and `get_issue_details` over STDIO.
4. `python -m week3.server.main_http` runs a Streamable HTTP MCP server at `/mcp`.
5. MCP Inspector can discover and call the same three tools over HTTP.
6. Remote deployment is documented and, if deployed, reachable.
7. Authentication can be enabled for HTTP mode.
8. Unauthenticated HTTP requests are rejected when auth is enabled.
9. Valid scoped bearer tokens are accepted when auth is enabled.
10. GitHub token and inbound bearer tokens are never leaked.
