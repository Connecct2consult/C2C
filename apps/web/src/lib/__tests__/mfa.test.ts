import { describe, expect, it } from "vitest";
import { mfaStepPath, normaliseCode, normaliseRecoveryCode } from "@/lib/mfa";

describe("normaliseRecoveryCode", () => {
  it("accepts the code however it is typed", () => {
    for (const ok of ["ABCD-EFGH-IJKL-MNOP", "abcd efgh ijkl mnop", " abcdefghijklmnop ", "AB2D-EF3H-IJ7L-MN6P"]) {
      expect(normaliseRecoveryCode(ok)).toMatch(/^[A-Z2-7]{16}$/);
    }
  });
  it("rejects wrong length or characters outside the code alphabet", () => {
    for (const bad of ["", "ABCD-EFGH-IJKL", "ABCD-EFGH-IJKL-MNOP-Q", "ABCD-EFGH-IJKL-MN0P", "ABCD-EFGH-IJKL-MN1P", null]) {
      expect(normaliseRecoveryCode(bad)).toBeNull();
    }
  });
});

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
