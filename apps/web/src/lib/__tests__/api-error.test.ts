import { describe, expect, it } from "vitest";
import { parseApiError } from "../api-error";

describe("parseApiError", () => {
  it("reads the backend error envelope", () => {
    const body = JSON.stringify({ error: { code: "forbidden", message: "Missing permission", request_id: "abc12345" } });
    expect(parseApiError(403, body)).toEqual({ status: 403, code: "forbidden", message: "Missing permission", requestId: "abc12345" });
  });
  it("falls back safely for non-JSON bodies", () => {
    expect(parseApiError(502, "<html>")).toMatchObject({ code: "server_error", status: 502 });
    expect(parseApiError(404, "")).toMatchObject({ code: "http_error" });
  });
});
