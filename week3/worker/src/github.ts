export interface IssueSummary {
  number: number;
  title: string;
  state: string;
  url: string;
  html_url: string;
  author: string | null;
  labels: string[];
  created_at: string | null;
  updated_at: string | null;
  comments_count: number;
  body: string | null;
}

export interface IssueComment {
  id: number;
  author: string | null;
  body: string | null;
  created_at: string | null;
  updated_at: string | null;
  html_url: string | null;
}

export interface IssueDetails extends IssueSummary {
  comments: IssueComment[];
}

const MAX_LIMIT = 50;
const MIN_LIMIT = 1;

const BODY_LIMIT = 2000;

function truncateBody(value: string | null): string | null {
  if (value === null) return null;
  if (value.length <= BODY_LIMIT) return value;
  return value.slice(0, BODY_LIMIT) + "...";
}

function redactSensitiveText(value: string): string {
  return value
    .replace(/github_pat_[A-Za-z0-9_]+/gi, "[REDACTED]")
    .replace(/gh[opsu]_[A-Za-z0-9_]+/gi, "[REDACTED]")
    .replace(/(Bearer\s+)[A-Za-z0-9._~+/=-]+/gi, "$1[REDACTED]")
    .replace(/(token\s+)[A-Za-z0-9._~+/=-]+/gi, "$1[REDACTED]")
    .replace(/([?&]access_token=)[^&\s]+/gi, "$1[REDACTED]");
}

function summaryFromJson(item: Record<string, unknown>): IssueSummary {
  const user = (item.user as Record<string, unknown> | null) ?? {};
  const labels = ((item.labels as Array<Record<string, unknown>>) ?? []).map(
    (l: Record<string, unknown>) => (l.name as string) ?? ""
  );
  return {
    number: item.number as number,
    title: (item.title as string) ?? "",
    state: (item.state as string) ?? "",
    url: (item.url as string) ?? "",
    html_url: (item.html_url as string) ?? "",
    author: (user.login as string) ?? null,
    labels,
    created_at: (item.created_at as string) ?? null,
    updated_at: (item.updated_at as string) ?? null,
    comments_count: (item.comments as number) ?? 0,
    body: truncateBody(item.body as string | null),
  };
}

function commentFromJson(item: Record<string, unknown>): IssueComment {
  const user = (item.user as Record<string, unknown> | null) ?? {};
  return {
    id: item.id as number,
    author: (user.login as string) ?? null,
    body: truncateBody(item.body as string | null),
    created_at: (item.created_at as string) ?? null,
    updated_at: (item.updated_at as string) ?? null,
    html_url: (item.html_url as string) ?? null,
  };
}

export class GitHubError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "GitHubError";
  }
}

export class GitHubValidationError extends GitHubError {
  constructor(message: string) {
    super(message);
    this.name = "GitHubValidationError";
  }
}

export class GitHubAuthError extends GitHubError {
  constructor(message: string) {
    super(message);
    this.name = "GitHubAuthError";
  }
}

export class GitHubNotFoundError extends GitHubError {
  constructor(message: string) {
    super(message);
    this.name = "GitHubNotFoundError";
  }
}

export class GitHubRateLimitError extends GitHubError {
  resetAt: string | null;

  constructor(message: string, resetAt: string | null = null) {
    super(message);
    this.name = "GitHubRateLimitError";
    this.resetAt = resetAt;
  }
}

export class GitHubServerError extends GitHubError {
  constructor(message: string) {
    super(message);
    this.name = "GitHubServerError";
  }
}

function clampLimit(value: number): number {
  return Math.min(Math.max(value, MIN_LIMIT), MAX_LIMIT);
}

function validateOwnerRepo(owner: string, repo: string): [string, string] {
  const cleanOwner = owner.trim();
  const cleanRepo = repo.trim();
  if (!cleanOwner) throw new GitHubValidationError("owner must not be empty");
  if (!cleanRepo) throw new GitHubValidationError("repo must not be empty");
  return [cleanOwner, cleanRepo];
}

function validateState(state: string): void {
  if (!["open", "closed", "all"].includes(state)) {
    throw new GitHubValidationError("state must be one of: open, closed, all");
  }
}

function validateIssueNumber(issueNumber: number): void {
  if (issueNumber <= 0) {
    throw new GitHubValidationError("issue_number must be greater than 0");
  }
}

function parseIntHeader(value: string | null): number | null {
  if (value === null) return null;
  const n = parseInt(value, 10);
  return isNaN(n) ? null : n;
}

async function errorMessage(response: Response): Promise<string> {
  try {
    const payload = (await response.json()) as Record<string, unknown>;
    const message = payload.message;
    if (typeof message === "string" && message) {
      return redactSensitiveText(message);
    }
  } catch {
    // ignore parse errors
  }
  return `GitHub API returned HTTP ${response.status}`;
}

function isRateLimited(response: Response, message: string): boolean {
  const remaining = response.headers.get("x-ratelimit-remaining");
  return (
    remaining === "0" ||
    response.status === 429 ||
    message.toLowerCase().includes("rate limit") ||
    message.toLowerCase().includes("secondary rate limit")
  );
}

export interface Env {
  GITHUB_TOKEN?: string;
  GITHUB_API_BASE_URL?: string;
  MCP_AUTH_ENABLED?: string;
  MCP_SERVER_URL?: string;
  MCP_AUTH_ISSUER?: string;
  MCP_AUTH_AUDIENCE?: string;
  MCP_AUTH_HS256_SECRET?: string;
  MCP_AUTH_REQUIRED_SCOPE?: string;
  ALLOWED_ORIGINS?: string;
}

export class GitHubClient {
  private baseUrl: string;
  private token: string | undefined;

  constructor(env: Env) {
    this.baseUrl = (env.GITHUB_API_BASE_URL || "https://api.github.com").replace(
      /\/$/,
      ""
    );
    this.token = env.GITHUB_TOKEN || undefined;
  }

  private headers(): Record<string, string> {
    const h: Record<string, string> = {
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "github-issues-mcp-worker",
    };
    if (this.token) {
      h["Authorization"] = `Bearer ${this.token}`;
    }
    return h;
  }

  private async request(
    path: string,
    params?: Record<string, string | number>
  ): Promise<Response> {
    const url = new URL(path, this.baseUrl);
    if (params) {
      for (const [key, value] of Object.entries(params)) {
        if (value !== undefined && value !== null && value !== "") {
          url.searchParams.set(key, String(value));
        }
      }
    }

    let response: Response;
    try {
      response = await fetch(url.toString(), {
        method: "GET",
        headers: this.headers(),
      });
    } catch (err) {
      throw new GitHubError("GitHub request failed");
    }

    if (response.ok) {
      return response;
    }

    const msg = await errorMessage(response);

    if (response.status === 401) {
      throw new GitHubAuthError(msg);
    }
    if (response.status === 403 && isRateLimited(response, msg)) {
      const resetAt = response.headers.get("x-ratelimit-reset");
      throw new GitHubRateLimitError(
        resetAt
          ? `${msg}. Rate limit resets at Unix timestamp ${resetAt}.`
          : msg,
        resetAt
      );
    }
    if (response.status === 404) {
      throw new GitHubNotFoundError(msg);
    }
    if (response.status === 429) {
      const resetAt = response.headers.get("x-ratelimit-reset");
      throw new GitHubRateLimitError(
        resetAt
          ? `${msg}. Rate limit resets at Unix timestamp ${resetAt}.`
          : msg,
        resetAt
      );
    }
    if (response.status >= 500 && response.status <= 599) {
      throw new GitHubServerError(msg);
    }
    throw new GitHubError(msg);
  }

  async listRepoIssues(
    owner: string,
    repo: string,
    state: string = "open",
    labels: string | null = null,
    limit: number = 10
  ): Promise<IssueSummary[]> {
    limit = clampLimit(limit);
    validateOwnerRepo(owner, repo);
    validateState(state);

    const response = await this.request(`/repos/${owner}/${repo}/issues`, {
      state,
      per_page: limit,
      ...(labels ? { labels } : {}),
    });

    const items = (await response.json()) as Array<Record<string, unknown>>;
    return items
      .filter((item) => !item.pull_request)
      .slice(0, limit)
      .map(summaryFromJson);
  }

  async searchRepoIssues(
    owner: string,
    repo: string,
    query: string,
    state: string = "open",
    labels: string | null = null,
    limit: number = 10
  ): Promise<IssueSummary[]> {
    limit = clampLimit(limit);
    validateOwnerRepo(owner, repo);
    validateState(state);

    const cleanQuery = query.trim();
    if (!cleanQuery) {
      throw new GitHubValidationError("query must not be empty");
    }

    const qualifiers = [`repo:${owner}/${repo}`, "is:issue", cleanQuery];
    if (state !== "all") {
      qualifiers.push(`state:${state}`);
    }
    if (labels) {
      for (const label of labels.split(",").map((l) => l.trim()).filter(Boolean)) {
        qualifiers.push(`label:"${label}"`);
      }
    }

    const response = await this.request("/search/issues", {
      q: qualifiers.join(" "),
      per_page: limit,
    });

    const data = (await response.json()) as { items?: Array<Record<string, unknown>> };
    return (data.items ?? []).slice(0, limit).map(summaryFromJson);
  }

  async getIssue(
    owner: string,
    repo: string,
    issueNumber: number
  ): Promise<IssueDetails> {
    validateOwnerRepo(owner, repo);
    validateIssueNumber(issueNumber);

    const response = await this.request(
      `/repos/${owner}/${repo}/issues/${issueNumber}`
    );
    const item = (await response.json()) as Record<string, unknown>;
    const summary = summaryFromJson(item);
    return { ...summary, comments: [] };
  }

  async listIssueComments(
    owner: string,
    repo: string,
    issueNumber: number,
    limit: number = 10
  ): Promise<IssueComment[]> {
    limit = clampLimit(limit);
    validateOwnerRepo(owner, repo);
    validateIssueNumber(issueNumber);

    const response = await this.request(
      `/repos/${owner}/${repo}/issues/${issueNumber}/comments`,
      { per_page: limit }
    );

    const items = (await response.json()) as Array<Record<string, unknown>>;
    return items.slice(0, limit).map(commentFromJson);
  }
}
