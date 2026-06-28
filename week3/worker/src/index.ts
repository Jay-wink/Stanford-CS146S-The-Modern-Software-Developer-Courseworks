import { Env } from "./github";
import { callTool, TOOL_DEFINITIONS, ToolResult } from "./tools";

const PROTOCOL_VERSION = "2025-06-18";
const METADATA_PATH = "/.well-known/oauth-protected-resource";
const DEFAULT_REQUIRED_SCOPE = "github-issues:read";

interface JsonRpcRequest {
  jsonrpc: "2.0";
  id?: number | string | null;
  method: string;
  params?: Record<string, unknown>;
}

interface JsonRpcResponse {
  jsonrpc: "2.0";
  id: number | string | null;
  result?: unknown;
  error?: {
    code: number;
    message: string;
    data?: unknown;
  };
}

interface AuthSettings {
  enabled: boolean;
  issuer: string;
  audience: string;
  requiredScope: string;
  secret?: string;
}

function envFlag(value: string | undefined): boolean {
  return ["1", "true", "yes", "on"].includes((value || "").toLowerCase());
}

function authSettings(request: Request, env: Env): AuthSettings {
  const url = new URL(request.url);
  const serverUrl = env.MCP_SERVER_URL || `${url.origin}/mcp`;
  return {
    enabled: envFlag(env.MCP_AUTH_ENABLED),
    issuer: (env.MCP_AUTH_ISSUER || url.origin).replace(/\/$/, ""),
    audience: env.MCP_AUTH_AUDIENCE || serverUrl,
    requiredScope: env.MCP_AUTH_REQUIRED_SCOPE || DEFAULT_REQUIRED_SCOPE,
    secret: env.MCP_AUTH_HS256_SECRET,
  };
}

function protectedResourceMetadata(request: Request, env: Env): Record<string, unknown> {
  const settings = authSettings(request, env);
  return {
    resource: settings.audience,
    authorization_servers: [settings.issuer],
    bearer_methods_supported: ["header"],
    resource_documentation: settings.audience,
    scopes_supported: settings.requiredScope ? [settings.requiredScope] : [],
  };
}

function base64UrlToBytes(value: string): Uint8Array {
  const normalized = value.replace(/-/g, "+").replace(/_/g, "/");
  const padded = normalized.padEnd(normalized.length + ((4 - normalized.length % 4) % 4), "=");
  const raw = atob(padded);
  const bytes = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i += 1) {
    bytes[i] = raw.charCodeAt(i);
  }
  return bytes;
}

function base64UrlToJson(value: string): Record<string, unknown> {
  return JSON.parse(new TextDecoder().decode(base64UrlToBytes(value))) as Record<string, unknown>;
}

async function verifyHs256(message: string, signature: string, secret: string): Promise<boolean> {
  const key = await crypto.subtle.importKey(
    "raw",
    new TextEncoder().encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["verify"]
  );
  return crypto.subtle.verify(
    "HMAC",
    key,
    base64UrlToBytes(signature),
    new TextEncoder().encode(message)
  );
}

function tokenScopes(payload: Record<string, unknown>): Set<string> {
  const scope = payload.scope;
  if (typeof scope === "string") {
    return new Set(scope.split(/\s+/).filter(Boolean));
  }
  if (Array.isArray(scope)) {
    return new Set(scope.map(String).filter(Boolean));
  }
  const scp = payload.scp;
  if (typeof scp === "string") {
    return new Set(scp.split(/\s+/).filter(Boolean));
  }
  if (Array.isArray(scp)) {
    return new Set(scp.map(String).filter(Boolean));
  }
  return new Set();
}

function audienceMatches(actual: unknown, expected: string): boolean {
  if (typeof actual === "string") return actual === expected;
  if (Array.isArray(actual)) return actual.includes(expected);
  return false;
}

function bearerChallenge(request: Request, settings: AuthSettings, error: string): string {
  const url = new URL(request.url);
  const metadataUrl = `${url.origin}${METADATA_PATH}`;
  const parts = [
    "Bearer",
    `realm="${settings.audience}"`,
    `error="${error}"`,
    `resource_metadata="${metadataUrl}"`,
  ];
  if (settings.requiredScope) {
    parts.push(`scope="${settings.requiredScope}"`);
  }
  return parts.join(" ");
}

function authError(
  request: Request,
  env: Env,
  status: number,
  error: string,
  description: string
): Response {
  const settings = authSettings(request, env);
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (status === 401) {
    headers["WWW-Authenticate"] = bearerChallenge(request, settings, error);
  }
  return withCors(
    new Response(JSON.stringify({ error, error_description: description }), {
      status,
      headers,
    }),
    request,
    env
  );
}

async function authorizeRequest(request: Request, env: Env): Promise<Response | null> {
  const settings = authSettings(request, env);
  if (!settings.enabled || request.method === "OPTIONS") {
    return null;
  }

  const authorization = request.headers.get("Authorization");
  if (!authorization) {
    return authError(request, env, 401, "invalid_request", "Missing bearer token");
  }
  const [scheme, token, extra] = authorization.split(/\s+/);
  if (scheme.toLowerCase() !== "bearer" || !token || extra) {
    return authError(request, env, 401, "invalid_token", "Malformed bearer token");
  }
  if (!settings.secret) {
    return authError(request, env, 401, "invalid_token", "Token verification secret is not configured");
  }

  try {
    const parts = token.split(".");
    if (parts.length !== 3) {
      return authError(request, env, 401, "invalid_token", "Malformed bearer token");
    }
    const [encodedHeader, encodedPayload, signature] = parts;
    const header = base64UrlToJson(encodedHeader);
    if (header.alg !== "HS256") {
      return authError(request, env, 401, "invalid_token", "Unsupported token signing algorithm");
    }
    const validSignature = await verifyHs256(
      `${encodedHeader}.${encodedPayload}`,
      signature,
      settings.secret
    );
    if (!validSignature) {
      return authError(request, env, 401, "invalid_token", "Invalid bearer token");
    }

    const payload = base64UrlToJson(encodedPayload);
    const now = Math.floor(Date.now() / 1000);
    if (typeof payload.exp !== "number" || payload.exp <= now) {
      return authError(request, env, 401, "invalid_token", "Invalid bearer token");
    }
    if (payload.iss !== settings.issuer) {
      return authError(request, env, 401, "invalid_token", "Invalid bearer token");
    }
    if (!audienceMatches(payload.aud, settings.audience)) {
      return authError(request, env, 401, "invalid_token", "Invalid bearer token");
    }
    if (settings.requiredScope && !tokenScopes(payload).has(settings.requiredScope)) {
      return authError(request, env, 403, "insufficient_scope", "Bearer token lacks required scope");
    }
  } catch {
    return authError(request, env, 401, "invalid_token", "Invalid bearer token");
  }

  return null;
}

function jsonResponse(
  body: JsonRpcResponse | null,
  status: number = 200,
  extraHeaders: Record<string, string> = {}
): Response {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...extraHeaders,
  };
  return new Response(body ? JSON.stringify(body) : null, {
    status,
    headers,
  });
}

function errorResponse(
  id: number | string | null,
  code: number,
  message: string
): Response {
  return jsonResponse({
    jsonrpc: "2.0",
    id: id ?? null,
    error: { code, message },
  });
}

function isOriginAllowed(request: Request, env: Env): boolean {
  const origin = request.headers.get("Origin");
  if (!origin) return true;

  const raw = (env as Record<string, string | undefined>).ALLOWED_ORIGINS;
  if (!raw) {
    const url = new URL(request.url);
    const hostOrigin = `${url.protocol}//${url.host}`;
    if (origin === hostOrigin) return true;
    if (origin === "http://127.0.0.1" || origin === "http://localhost") return true;
    if (origin.startsWith("http://127.0.0.1:") || origin.startsWith("http://localhost:")) return true;
    if (origin.startsWith("moz-extension://") || origin.startsWith("chrome-extension://")) return true;
    return true;
  }

  const allowed = raw
    .split(",")
    .map((o) => o.trim().replace(/\/$/, ""))
    .filter(Boolean);

  return allowed.some(
    (a) => a === origin || a === "*" || origin.startsWith(a + ":") || ("https://" + a) === origin
  );
}

function buildCorsHeaders(request: Request, env: Env): Record<string, string> {
  const origin = request.headers.get("Origin");
  if (!origin) return {};

  if (!isOriginAllowed(request, env)) return {};

  const requestedHeaders = request.headers.get("Access-Control-Request-Headers");

  return {
    "Access-Control-Allow-Origin": origin,
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS, DELETE",
    "Access-Control-Allow-Headers":
      requestedHeaders ||
      "Content-Type, Authorization, Mcp-Session-Id, MCP-Protocol-Version, Last-Event-ID, X-Requested-With, Accept, Cache-Control",
    "Access-Control-Expose-Headers": "Mcp-Session-Id, MCP-Protocol-Version",
    "Access-Control-Allow-Credentials": "true",
    "Access-Control-Max-Age": "86400",
    "Vary": "Origin, Access-Control-Request-Method, Access-Control-Request-Headers",
  };
}

function sessionId(): string {
  return crypto.randomUUID();
}

function withCors(response: Response, request: Request, env: Env): Response {
  const extra = buildCorsHeaders(request, env);
  if (Object.keys(extra).length === 0) return response;
  const headers = new Headers(response.headers);
  for (const [key, value] of Object.entries(extra)) {
    if (!headers.has(key)) {
      headers.set(key, value);
    }
  }
  return new Response(response.body, {
    status: response.status,
    statusText: response.statusText,
    headers,
  });
}

function sseResponse(request: Request, env: Env): Response {
  const encoder = new TextEncoder();
  let heartbeat: ReturnType<typeof setInterval> | undefined;

  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      controller.enqueue(encoder.encode(": connected\n\n"));
      heartbeat = setInterval(() => {
        controller.enqueue(encoder.encode(": ping\n\n"));
      }, 15000);

      request.signal.addEventListener("abort", () => {
        if (heartbeat !== undefined) clearInterval(heartbeat);
        controller.close();
      });
    },
    cancel() {
      if (heartbeat !== undefined) clearInterval(heartbeat);
    },
  });

  return withCors(
    new Response(stream, {
      status: 200,
      headers: {
        "Content-Type": "text/event-stream",
        "Cache-Control": "no-cache, no-transform",
      },
    }),
    request,
    env
  );
}

async function handleInitialize(
  id: number | string | null
): Promise<Response> {
  const result = {
    protocolVersion: PROTOCOL_VERSION,
    capabilities: { tools: {} },
    serverInfo: { name: "github-issues", version: "0.1.0" },
  };
  return jsonResponse(
    { jsonrpc: "2.0", id: id ?? null, result },
    200,
    { "Mcp-Session-Id": sessionId() }
  );
}

async function handleToolsList(
  id: number | string | null
): Promise<Response> {
  return jsonResponse({
    jsonrpc: "2.0",
    id: id ?? null,
    result: { tools: TOOL_DEFINITIONS },
  });
}

async function handleToolsCall(
  id: number | string | null,
  params: Record<string, unknown> | undefined,
  env: Env
): Promise<Response> {
  const name = params?.name as string | undefined;
  const args = (params?.arguments as Record<string, unknown>) ?? {};

  if (!name) {
    return errorResponse(id ?? null, -32602, "Missing tool name");
  }

  const toolNames = TOOL_DEFINITIONS.map((t) => t.name);
  if (!toolNames.includes(name)) {
    return errorResponse(id ?? null, -32602, `Unknown tool: ${name}`);
  }

  try {
    const result: ToolResult = await callTool(env, name, args);
    return jsonResponse({
      jsonrpc: "2.0",
      id: id ?? null,
      result: {
        content: [
          {
            type: "text",
            text: JSON.stringify(result),
          },
        ],
        isError: result.ok === false,
      },
    });
  } catch (err) {
    const message = err instanceof Error ? err.message : "Internal error";
    return errorResponse(id ?? null, -32603, message);
  }
}

async function handleMcp(request: Request, env: Env): Promise<Response> {
  if (!isOriginAllowed(request, env)) {
    return withCors(
      jsonResponse(
        { jsonrpc: "2.0", id: null, error: { code: -32000, message: "Origin not allowed" } },
        403
      ),
      request,
      env
    );
  }

  if (request.method === "OPTIONS") {
    return withCors(new Response(null, { status: 204 }), request, env);
  }

  const authResponse = await authorizeRequest(request, env);
  if (authResponse) {
    return authResponse;
  }

  if (request.method !== "GET" && request.method !== "POST") {
    return withCors(
      new Response("Method Not Allowed", {
        status: 405,
        headers: { "Allow": "GET, POST, OPTIONS" },
      }),
      request,
      env
    );
  }

  if (request.method === "GET") {
    return sseResponse(request, env);
  }

  let body: JsonRpcRequest;
  try {
    body = (await request.json()) as JsonRpcRequest;
  } catch {
    return withCors(
      errorResponse(null, -32700, "Invalid JSON"),
      request,
      env
    );
  }

  if (!body || typeof body.method !== "string") {
    return withCors(
      errorResponse(body?.id ?? null, -32600, "Invalid Request"),
      request,
      env
    );
  }

  let response: Response;

  switch (body.method) {
    case "initialize":
      response = await handleInitialize(body.id ?? null);
      break;
    case "notifications/initialized":
      response = new Response(null, { status: 202 });
      break;
    case "ping":
      response = jsonResponse({
        jsonrpc: "2.0",
        id: body.id ?? null,
        result: {},
      });
      break;
    case "tools/list":
      response = await handleToolsList(body.id ?? null);
      break;
    case "tools/call":
      response = await handleToolsCall(body.id ?? null, body.params, env);
      break;
    default:
      if (body.id == null) {
        response = new Response(null, { status: 202 });
      } else {
        response = errorResponse(body.id, -32601, `Method not found: ${body.method}`);
      }
      break;
  }

  return withCors(response, request, env);
}

function notFound(request: Request, env: Env): Response {
  return withCors(
    new Response("Not Found", { status: 404 }),
    request,
    env
  );
}

export default {
  async fetch(request: Request, env: Record<string, string | undefined>): Promise<Response> {
    const url = new URL(request.url);
    if (url.pathname === METADATA_PATH) {
      return withCors(
        new Response(JSON.stringify(protectedResourceMetadata(request, env as unknown as Env)), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
        request,
        env as unknown as Env
      );
    }
    if (url.pathname !== "/mcp") {
      return notFound(request, env as unknown as Env);
    }
    return handleMcp(request, env as unknown as Env);
  },
};

export type { Env };
