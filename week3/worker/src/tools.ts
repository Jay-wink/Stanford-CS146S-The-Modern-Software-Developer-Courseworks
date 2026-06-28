import {
  GitHubClient,
  GitHubError,
  GitHubValidationError,
  GitHubAuthError,
  GitHubRateLimitError,
  GitHubNotFoundError,
  GitHubServerError,
  IssueSummary,
  IssueDetails,
  Env,
} from "./github";

type IssueState = "open" | "closed" | "all";

const MAX_LIMIT = 50;
const MIN_LIMIT = 1;

export interface ToolResult {
  ok: boolean;
  metadata?: Record<string, unknown>;
  issues?: IssueSummary[];
  issue?: IssueDetails;
  message?: string;
  error?: {
    type: string;
    message: string;
    details: Record<string, unknown>;
  };
}

function clampCount(value: number): number {
  return Math.min(Math.max(value, MIN_LIMIT), MAX_LIMIT);
}

function cleanOwnerRepo(owner: string, repo: string): [string, string] {
  return [owner.trim(), repo.trim()];
}

function successResponse(
  owner: string,
  repo: string,
  issues: IssueSummary[],
  filters: Record<string, unknown>,
  query?: string
): ToolResult {
  const metadata: Record<string, unknown> = {
    owner,
    repo,
    filters,
    count: issues.length,
  };
  if (query !== undefined) {
    metadata["query"] = query;
  }
  const result: ToolResult = { ok: true, metadata, issues };
  if (issues.length === 0) {
    result.message = "No matching issues found.";
  }
  return result;
}

function singleSuccessResponse(
  owner: string,
  repo: string,
  issue: IssueDetails,
  filters: Record<string, unknown>
): ToolResult {
  const metadata: Record<string, unknown> = {
    owner,
    repo,
    filters,
    count: 1,
    issue_number: filters.issue_number,
    include_comments: filters.include_comments,
    max_comments: filters.max_comments,
    comment_count: issue.comments.length,
  };
  return { ok: true, metadata, issue };
}

function errorResponse(err: unknown): ToolResult {
  let errorType = "github_client_error";
  const details: Record<string, unknown> = {};

  if (err instanceof GitHubValidationError) {
    errorType = "validation_error";
  } else if (err instanceof GitHubAuthError) {
    errorType = "github_auth_error";
  } else if (err instanceof GitHubRateLimitError) {
    errorType = "github_rate_limit_error";
    if (err.resetAt) {
      details["rate_limit_reset"] = err.resetAt;
    }
  } else if (err instanceof GitHubNotFoundError) {
    errorType = "github_not_found_error";
  } else if (err instanceof GitHubServerError) {
    errorType = "github_server_error";
  }

  return {
    ok: false,
    error: {
      type: errorType,
      message:
        err instanceof Error
          ? err.message || "GitHub request failed."
          : "GitHub request failed.",
      details,
    },
  };
}

export async function listRepoIssuesTool(
  env: Env,
  owner: string,
  repo: string,
  state: IssueState = "open",
  labels?: string,
  limit: number = 10
): Promise<ToolResult> {
  try {
    const [cleanOwner, cleanRepo] = cleanOwnerRepo(owner, repo);
    const clamped = clampCount(limit);
    const client = new GitHubClient(env);
    const issues = await client.listRepoIssues(
      cleanOwner,
      cleanRepo,
      state,
      labels ?? null,
      clamped
    );
    return successResponse(cleanOwner, cleanRepo, issues, {
      state,
      labels: labels ?? null,
      limit: clamped,
    });
  } catch (err) {
    return errorResponse(err);
  }
}

export async function searchRepoIssuesTool(
  env: Env,
  owner: string,
  repo: string,
  query: string,
  state: IssueState = "open",
  labels?: string,
  limit: number = 10
): Promise<ToolResult> {
  try {
    const [cleanOwner, cleanRepo] = cleanOwnerRepo(owner, repo);
    const clamped = clampCount(limit);
    const cleanQuery = query.trim();
    const client = new GitHubClient(env);
    const issues = await client.searchRepoIssues(
      cleanOwner,
      cleanRepo,
      cleanQuery,
      state,
      labels ?? null,
      clamped
    );
    return successResponse(
      cleanOwner,
      cleanRepo,
      issues,
      { state, labels: labels ?? null, limit: clamped },
      cleanQuery
    );
  } catch (err) {
    return errorResponse(err);
  }
}

export async function getIssueDetailsTool(
  env: Env,
  owner: string,
  repo: string,
  issue_number: number,
  include_comments: boolean = true,
  max_comments: number = 10
): Promise<ToolResult> {
  try {
    const [cleanOwner, cleanRepo] = cleanOwnerRepo(owner, repo);
    const commentLimit = clampCount(max_comments);
    const client = new GitHubClient(env);
    const issue = await client.getIssue(cleanOwner, cleanRepo, issue_number);
    if (include_comments) {
      issue.comments = await client.listIssueComments(
        cleanOwner,
        cleanRepo,
        issue_number,
        commentLimit
      );
    }
    return singleSuccessResponse(cleanOwner, cleanRepo, issue, {
      issue_number,
      include_comments,
      max_comments: commentLimit,
    });
  } catch (err) {
    return errorResponse(err);
  }
}

export const TOOL_DEFINITIONS = [
  {
    name: "list_repo_issues",
    description:
      "List read-only GitHub issues for a repository. Supports state, comma-separated labels, and a result limit.",
    inputSchema: {
      type: "object",
      properties: {
        owner: { type: "string" },
        repo: { type: "string" },
        state: { type: "string", enum: ["open", "closed", "all"] },
        labels: { type: "string" },
        limit: { type: "integer", default: 10 },
      },
      required: ["owner", "repo"],
    },
  },
  {
    name: "search_repo_issues",
    description:
      "Search read-only GitHub issues within one repository by keyword. Supports state, comma-separated labels, and a result limit.",
    inputSchema: {
      type: "object",
      properties: {
        owner: { type: "string" },
        repo: { type: "string" },
        query: { type: "string" },
        state: { type: "string", enum: ["open", "closed", "all"] },
        labels: { type: "string" },
        limit: { type: "integer", default: 10 },
      },
      required: ["owner", "repo", "query"],
    },
  },
  {
    name: "get_issue_details",
    description:
      "Fetch read-only details for one GitHub issue, optionally including recent comments.",
    inputSchema: {
      type: "object",
      properties: {
        owner: { type: "string" },
        repo: { type: "string" },
        issue_number: { type: "integer" },
        include_comments: { type: "boolean", default: true },
        max_comments: { type: "integer", default: 10 },
      },
      required: ["owner", "repo", "issue_number"],
    },
  },
];

export async function callTool(
  env: Env,
  name: string,
  args: Record<string, unknown>
): Promise<ToolResult> {
  switch (name) {
    case "list_repo_issues":
      return listRepoIssuesTool(
        env,
        args.owner as string,
        args.repo as string,
        (args.state as IssueState) || "open",
        args.labels as string | undefined,
        (args.limit as number) ?? 10
      );
    case "search_repo_issues":
      return searchRepoIssuesTool(
        env,
        args.owner as string,
        args.repo as string,
        args.query as string,
        (args.state as IssueState) || "open",
        args.labels as string | undefined,
        (args.limit as number) ?? 10
      );
    case "get_issue_details":
      return getIssueDetailsTool(
        env,
        args.owner as string,
        args.repo as string,
        args.issue_number as number,
        args.include_comments !== false,
        (args.max_comments as number) ?? 10
      );
    default:
      return {
        ok: false,
        error: {
          type: "validation_error",
          message: `Unknown tool: ${name}`,
          details: {},
        },
      };
  }
}
