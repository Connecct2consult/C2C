import { describe, expect, it } from "vitest";
import { mfaStepPath, normaliseCode } from "@/lib/mfa";

describe("normaliseCode", () => {
  it("accepts 6 digits, with or without spaces", () => {
    expect(normaliseCode("123456")).toBe("123456");
    expect(normaliseCode(" 123 456 ")).toBe("123456");
  });
  it("rejects anything else", () => {
    for (const bad of ["", "12345", "1234567", "12a456", null, undefined]) expect(normaliseCode(bad)).toBeNull();
  });
});

describe("mfaStepPath", () => {
  it("keeps the return path, encoded", () => {
    expect(mfaStepPath("/app/orgs/1?x=2")).toBe("/login/mfa?next=%2Fapp%2Forgs%2F1%3Fx%3D2");
  });
});
