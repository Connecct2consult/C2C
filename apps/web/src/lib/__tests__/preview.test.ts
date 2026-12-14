import { afterEach, describe, expect, it, vi } from "vitest";
import { isPreviewMode, previewPasswordOk } from "../preview";

const basic = (user: string, pass: string) => `Basic ${btoa(`${user}:${pass}`)}`;

describe("review preview password", () => {
  it("lets everything through when no password is set (laptop and production)", () => {
    expect(previewPasswordOk(null, undefined, false)).toBe(true);
    expect(previewPasswordOk(null, "", false)).toBe(true);
  });
  it("stays locked in preview mode if the password was never set", () => {
    expect(previewPasswordOk(null, undefined, true)).toBe(false);
    expect(previewPasswordOk(basic("reviewer", "anything"), "", true)).toBe(false);
  });
  it("asks for the password when one is set", () => {
    expect(previewPasswordOk(null, "synthetic-pass")).toBe(false);
    expect(previewPasswordOk("Bearer abc", "synthetic-pass")).toBe(false);
  });
  it("accepts the right password with any user name", () => {
    expect(previewPasswordOk(basic("reviewer", "synthetic-pass"), "synthetic-pass")).toBe(true);
    expect(previewPasswordOk(basic("", "synthetic-pass"), "synthetic-pass")).toBe(true);
  });
  it("refuses a wrong, partial or garbled password", () => {
    expect(previewPasswordOk(basic("reviewer", "synthetic-pas"), "synthetic-pass")).toBe(false);
    expect(previewPasswordOk(basic("reviewer", "synthetic-passX"), "synthetic-pass")).toBe(false);
    expect(previewPasswordOk("Basic !!!not-base64", "synthetic-pass")).toBe(false);
    expect(previewPasswordOk(`Basic ${btoa("no-colon")}`, "synthetic-pass")).toBe(false);
  });
});

describe("preview mode switch", () => {
  afterEach(() => vi.unstubAllEnvs());
  it("is off unless NEXT_PUBLIC_PREVIEW_MODE is exactly true", () => {
    vi.stubEnv("NEXT_PUBLIC_PREVIEW_MODE", "");
    expect(isPreviewMode()).toBe(false);
    vi.stubEnv("NEXT_PUBLIC_PREVIEW_MODE", "yes");
    expect(isPreviewMode()).toBe(false);
    vi.stubEnv("NEXT_PUBLIC_PREVIEW_MODE", "true");
    expect(isPreviewMode()).toBe(true);
  });
});
