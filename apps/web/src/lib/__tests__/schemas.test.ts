import { describe, expect, it } from "vitest";
import { credentialsSchema, fieldErrors, passwordChangeSchema } from "../../app/(auth)/schemas";

describe("credentialsSchema", () => {
  it("accepts valid credentials", () => {
    expect(credentialsSchema.safeParse({ email: "a@example.com", password: "longenough" }).success).toBe(true);
  });
  it("reports field errors", () => {
    const r = credentialsSchema.safeParse({ email: "nope", password: "short" });
    expect(r.success).toBe(false);
    if (!r.success) expect(Object.keys(fieldErrors(r.error)).sort()).toEqual(["email", "password"]);
  });
});

describe("passwordChangeSchema", () => {
  const ok = { current: "old-password", password: "new-password", confirm: "new-password" };
  it("accepts a new password typed twice", () => {
    expect(passwordChangeSchema.safeParse(ok).success).toBe(true);
  });
  it("needs the current one, 8+ characters, the same twice, and a real change", () => {
    const errs = (v: Record<string, string>) => {
      const r = passwordChangeSchema.safeParse(v);
      return r.success ? {} : fieldErrors(r.error);
    };
    expect(errs({ ...ok, current: "" }).current).toBe("required");
    expect(errs({ ...ok, password: "short", confirm: "short" }).password).toBe("passwordMin");
    expect(errs({ ...ok, confirm: "different" }).confirm).toBe("passwordMismatch");
    expect(errs({ current: "same-password", password: "same-password", confirm: "same-password" }).password).toBe("passwordSame");
  });
});
