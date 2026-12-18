import { describe, expect, it } from "vitest";
import { agentName, canRetry, isFinished, requestProblem, statusKey, statusTone } from "../tasks";

describe("tasks", () => {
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
  it("names AI employees and offers 'try again' only after a failure", () => {
    const agents = [{ key: "finance", name: "Finance AI", description: "", kind: "specialist" }];
    expect(agentName(agents, "finance")).toBe("Finance AI");
    expect(agentName(agents, "retired")).toBe("retired");
    expect(canRetry({ status: "failed" })).toBe(true);
    expect(canRetry({ status: "completed" })).toBe(false);
  });
});
