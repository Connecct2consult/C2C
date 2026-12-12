export type ParsedApiError = { status: number; code: string; message: string; requestId?: string };

/** Parses the backend's {"error": {code, message, request_id}} envelope; tolerates anything else. */
export function parseApiError(status: number, body: string): ParsedApiError {
  try {
    const parsed = JSON.parse(body) as { error?: { code?: unknown; message?: unknown; request_id?: unknown } };
    const e = parsed.error;
    if (e && typeof e.code === "string" && typeof e.message === "string") {
      return {
        status,
        code: e.code,
        message: e.message,
        requestId: typeof e.request_id === "string" ? e.request_id : undefined,
      };
    }
  } catch {
    // not JSON
  }
  return { status, code: status >= 500 ? "server_error" : "http_error", message: `Request failed (${status})` };
}
