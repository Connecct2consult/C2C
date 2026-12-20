import { describe, expect, it, vi } from "vitest";
import { WAKE_EVERY_MS, wakeApi } from "../wake-api";

describe("waking the sleeping API", () => {
  it("asks once, then not again for five minutes, and survives a failure", async () => {
    const request = vi.fn().mockRejectedValue(new Error("down"));
    await expect(wakeApi(0, request)).resolves.toBeUndefined();
    expect(String(request.mock.calls[0]?.[0])).toMatch(/\/health\/ready$/);
    expect(wakeApi(WAKE_EVERY_MS - 1, request)).toBeNull();
    expect(request).toHaveBeenCalledTimes(1);
    await wakeApi(WAKE_EVERY_MS, request);
    expect(request).toHaveBeenCalledTimes(2);
  });
});
