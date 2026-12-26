import { describe, expect, it } from "vitest";
import { type RosterTask, buildRoster, handledBy, rosterCounts, rosterIsLive, weekActivity } from "../roster";
import type { Agent } from "../tasks";

const agents: Agent[] = [
  { key: "executive", name: "Executive AI", description: "Leads", kind: "executive" },
  { key: "finance", name: "Finance AI", description: "Numbers", kind: "specialist" },
  { key: "marketing", name: "Marketing AI", description: "Campaigns", kind: "specialist" },
  { key: "sales", name: "Sales AI", description: "Deals", kind: "specialist" },
];

type Step = RosterTask["steps"][number];
const step = (agent_key: string, kind: string, status: string, position: number): Step => ({
  agent_key, kind, status, position, attempts: 0, error: null, input_tokens: 0, instruction: null, model: null,
  output: null, output_tokens: 0, tool_calls: 0, units: 0,
});
const task = (id: string, status: string, created_at: string, steps: Step[]): RosterTask => ({
  id, title: `Task ${id}`, status, created_at, finished_at: null, steps,
});

describe("roster", () => {
  it("shows everyone ready when there are no tasks", () => {
    const r = buildRoster(agents, []);
    expect(r.map((e) => e.state)).toEqual(["idle", "idle", "idle", "idle"]);
    expect(r[0].agent.key).toBe("executive");
    expect(rosterIsLive(r)).toBe(false);
  });

  it("marks the specialist with a running step as working and the lead as next", () => {
    const r = buildRoster(agents, [
      task("a", "running", "2026-12-19T10:00:00Z", [
        step("executive", "plan", "completed", 0),
        step("finance", "specialist", "running", 1),
        step("executive", "consolidate", "pending", 2),
      ]),
    ]);
    const by = Object.fromEntries(r.map((e) => [e.agent.key, e]));
    expect(by.finance.state).toBe("working");
    expect(by.finance.task?.title).toBe("Task a");
    expect(by.executive.state).toBe("next");
    expect(by.sales.state).toBe("idle");
    expect(rosterIsLive(r)).toBe(true);
    expect(r.map((e) => e.agent.key)).toEqual(["executive", "finance", "marketing", "sales"]);
  });

  it("gives a freshly queued task to the lead", () => {
    const r = buildRoster(agents, [task("q", "queued", "2026-12-19T10:00:00Z", [])]);
    expect(r[0].state).toBe("working");
  });

  it("asks the person when a task needs input, before an older finished task", () => {
    const r = buildRoster(agents, [
      task("old", "completed", "2026-12-18T10:00:00Z", [step("marketing", "specialist", "completed", 1)]),
      task("ask", "needs_input", "2026-12-19T09:00:00Z", [
        step("executive", "plan", "completed", 0),
        step("marketing", "specialist", "completed", 1),
      ]),
    ]);
    const by = Object.fromEntries(r.map((e) => [e.agent.key, e]));
    expect(by.marketing.state).toBe("waiting");
    expect(by.marketing.task?.id).toBe("ask");
    expect(by.executive.state).toBe("waiting");
    expect(rosterCounts(r)).toEqual({ working: 0, waiting: 2, ready: 2 });
  });

  it("counts the last seven days of tasks, oldest first, and ignores older ones", () => {
    const week = weekActivity(
      [
        { created_at: "2026-12-19T08:00:00Z", status: "completed" },
        { created_at: "2026-12-19T09:00:00Z", status: "running" },
        { created_at: "2026-12-19T10:00:00Z", status: "failed" },
        { created_at: "2026-12-19T11:00:00Z", status: "needs_input" },
        { created_at: "2026-12-13T09:00:00Z", status: "completed" },
        { created_at: "2026-12-12T23:59:00Z", status: "completed" },
      ],
      "2026-12-19",
    );
    expect(week).toHaveLength(7);
    expect(week[0]).toEqual({ day: "2026-12-13", finished: 1, failed: 0, other: 0 });
    expect(week[6]).toEqual({ day: "2026-12-19", finished: 1, failed: 1, other: 2 });
  });

  it("names the specialists who handled a task, or the lead", () => {
    expect(handledBy({ steps: [step("executive", "plan", "completed", 0), step("finance", "specialist", "completed", 1)] }, agents)).toEqual(["Finance AI"]);
    expect(handledBy({ steps: [] }, agents)).toEqual(["Executive AI"]);
  });

  it("remembers the newest finished task", () => {
    const r = buildRoster(agents, [
      task("one", "completed", "2026-12-17T10:00:00Z", [step("sales", "specialist", "completed", 1)]),
      task("two", "completed", "2026-12-18T10:00:00Z", [step("sales", "specialist", "completed", 1)]),
    ]);
    expect(r.find((e) => e.agent.key === "sales")?.task?.id).toBe("two");
  });
});
