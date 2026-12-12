import { describe, expect, it } from "vitest";
import { credentialsSchema, fieldErrors } from "../../app/(auth)/schemas";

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
