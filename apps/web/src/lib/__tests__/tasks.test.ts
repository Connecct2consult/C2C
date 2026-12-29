import { describe, expect, it } from "vitest";
import { ATTACH_MAX, agentName, attachmentIds, canRetry, followUpRequest, isFinished, requestProblem, statusKey, statusTone } from "../tasks";

describe("tasks", () => {
  it("sends each attached file once, at most ATTACH_MAX, and only ids", () => {
    const id = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
    expect(attachmentIds([id(1), id(2), id(1), "not-an-id", "../x"])).toEqual([id(1), id(2)]);
    expect(attachmentIds([])).toEqual([]);
    expect(attachmentIds(Array.from({ length: ATTACH_MAX }, (_, i) => id(i)))).toHaveLength(ATTACH_MAX);
    expect(attachmentIds(Array.from({ length: ATTACH_MAX + 1 }, (_, i) => id(i)))).toBeNull();
  });

  it("knows which statuses are final", () => {
    expect(["completed", "failed", "needs_input"].every(isFinished)).toBe(true);
    expect(["queued", "running"].some(isFinished)).toBe(false);
  });
  it("maps unknown statuses to 'running' for display", () => {
    expect(statusKey("completed")).toBe("completed");
    expect(statusKey("something-new")).toBe("running");
  });
  it("colours statuses with design tokens", () => {
    expect(statusTone("failed")).toContain("text-danger");
    expect(statusTone("completed")).toContain("text-success");
    expect(statusTone("queued")).toContain("text-text-muted");
  });
  it("checks request length like the API (5 to 4,000 characters, trimmed)", () => {
    expect(requestProblem("  hi  ")).toBe("short");
    expect(requestProblem("Hello")).toBeNull();
    expect(requestProblem("x".repeat(4000))).toBeNull();
    expect(requestProblem("x".repeat(4001))).toBe("long");
  });
  it("builds a follow-up request with the first request, the question and the answer", () => {
    const labels = { asked: "The Executive AI asked:", answer: "My answer:" };
    const text = followUpRequest("Plan a budget", " Which costs? ", " Rent 8,000 ", labels);
    expect(text).toBe("Plan a budget\n\nThe Executive AI asked:\nWhich costs?\n\nMy answer:\nRent 8,000");
    const long = followUpRequest("a".repeat(4000), "q".repeat(4000), "z".repeat(5000), labels);
    expect(long.length).toBeLessThanOrEqual(4000);
    expect(long.endsWith("z".repeat(2000))).toBe(true);
    expect(long).toContain("My answer:");
  });
  it("names AI employees and offers 'try again' only after a failure", () => {
    const agents = [{ key: "finance", name: "David", title: "Finance AI", face: "david", description: "", kind: "specialist" }];
    expect(agentName(agents, "finance")).toBe("David (Finance AI)");
    expect(agentName(agents, "retired")).toBe("retired");
    expect(canRetry({ status: "failed" })).toBe(true);
    expect(canRetry({ status: "completed" })).toBe(false);
    expect(canRetry({ status: "failed", can_retry: false })).toBe(false);
    expect(canRetry({ status: "failed", can_retry: true })).toBe(true);
  });
});
