export const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId: string | null;

  constructor(status: number, code: string, message: string, requestId: string | null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
  }
}

interface ErrorPayload {
  error?: { code?: string; message?: string; request_id?: string | null };
}

export interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH";
  // The access token is passed per call. It is never written to storage.
  token?: string | null;
  json?: unknown;
  body?: Blob;
  contentType?: string;
  accept?: "json" | "blob";
}

let unauthorizedHandler: (() => void) | null = null;

/** Called when a signed-in request gets 401, for example after the 15 minute token expires. */
export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (options.token) {
    headers.Authorization = `Bearer ${options.token}`;
  }
  let body: BodyInit | undefined;
  if (options.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.json);
  } else if (options.body !== undefined) {
    body = options.body;
    if (options.contentType) {
      headers["Content-Type"] = options.contentType;
    }
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method: options.method ?? "GET",
      headers,
      body,
    });
  } catch {
    throw new ApiError(0, "network_error", "Could not reach the server. Check your connection.", null);
  }

  if (!response.ok) {
    const payload = (await response.json().catch(() => null)) as ErrorPayload | null;
    const error = payload?.error;
    const requestId = error?.request_id ?? response.headers.get("X-Request-ID");
    if (response.status === 401 && options.token) {
      unauthorizedHandler?.();
    }
    throw new ApiError(
      response.status,
      error?.code ?? "http_error",
      error?.message ?? "The request failed.",
      requestId,
    );
  }

  if (options.accept === "blob") {
    return (await response.blob()) as T;
  }
  return (await response.json()) as T;
}

/** A message that is safe to show to the user. */
export function messageOf(error: unknown): string {
  if (error instanceof ApiError) {
    return error.message;
  }
  return "Something went wrong. Try again.";
}
