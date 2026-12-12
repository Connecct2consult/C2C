import { describe, expect, it } from "vitest";
import { isProtectedPath, safeNextPath } from "../routes";

describe("isProtectedPath", () => {
  it.each(["/app", "/app/orgs/1/members", "/invite/abc"])("protects %s", (p) => expect(isProtectedPath(p)).toBe(true));
  it.each(["/", "/login", "/register", "/application", "/apple"])("leaves %s public", (p) =>
    expect(isProtectedPath(p)).toBe(false),
  );
});

describe("safeNextPath (open-redirect guard)", () => {
  it("keeps same-site relative paths", () => expect(safeNextPath("/app/orgs/x")).toBe("/app/orgs/x"));
  it.each(["https://evil.example", "//evil.example", "/\\evil.example", "javascript:alert(1)", "", null, undefined])(
    "rejects %s",
    (n) => expect(safeNextPath(n)).toBe("/app"),
  );
});
