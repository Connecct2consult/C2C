import type { Agent, Task } from "./tasks";

/** What each AI employee is doing right now, worked out from the organisation's latest tasks
 *  (the dashboard's "Working for you right now" roster). Only shapes what the page shows: the API
 *  decides which tasks a person may see. */

export const ROSTER_STATES = ["working", "waiting", "next", "done", "idle"] as const;
export type RosterState = (typeof ROSTER_STATES)[number];

export type RosterEntry = {
  agent: Agent;
  state: RosterState;
  task: { id: string; title: string; at: string } | null;
};

const ACTIVE = new Set(["queued", "running"]);
/** Lower comes first: an employee shows the most pressing thing it is part of. */
const RANK: Record<RosterState, number> = { working: 0, waiting: 1, next: 2, done: 3, idle: 4 };

export type RosterTask = Pick<Task, "id" | "title" | "status" | "created_at" | "finished_at" | "steps">;

function stateIn(task: RosterTask, agentKey: string, lead: boolean): RosterState | null {
  const steps = task.steps.filter((s) => s.agent_key === agentKey);
  if (ACTIVE.has(task.status)) {
    if (steps.some((s) => s.status === "running")) return "working";
    // A task with no step started yet is being picked up by the lead (the Executive AI).
    if (lead && task.steps.every((s) => s.status === "pending")) return "working";
    if (steps.some((s) => s.status === "pending")) return "next";
    if (steps.some((s) => s.status === "completed")) return "done";
    return null;
  }
  if (task.status === "needs_input") {
    // The lead asks the question; a specialist that was part of it waits too.
    if (lead || steps.length > 0) return "waiting";
    return null;
  }
  if (task.status === "completed" && steps.some((s) => s.status === "completed")) return "done";
  return null;
}

/** One entry per AI employee: the lead first, then busiest first, then by name. */
export function buildRoster(agents: readonly Agent[], tasks: readonly RosterTask[]): RosterEntry[] {
  const newest = [...tasks].sort((a, b) => b.created_at.localeCompare(a.created_at));
  const entries = agents.map((agent): RosterEntry => {
    const lead = agent.kind === "executive";
    let best: RosterEntry = { agent, state: "idle", task: null };
    for (const task of newest) {
      const state = stateIn(task, agent.key, lead);
      if (state && RANK[state] < RANK[best.state]) {
        best = { agent, state, task: { id: task.id, title: task.title, at: task.finished_at ?? task.created_at } };
      }
    }
    return best;
  });
  return entries.sort(
    (a, b) =>
      Number(b.agent.kind === "executive") - Number(a.agent.kind === "executive") ||
      RANK[a.state] - RANK[b.state] ||
      a.agent.name.localeCompare(b.agent.name),
  );
}

export function rosterCounts(entries: readonly RosterEntry[]): Record<"working" | "waiting" | "ready", number> {
  return {
    working: entries.filter((e) => e.state === "working" || e.state === "next").length,
    waiting: entries.filter((e) => e.state === "waiting").length,
    ready: entries.filter((e) => e.state === "done" || e.state === "idle").length,
  };
}

export type DayActivity = { day: string; finished: number; failed: number; other: number };

/** Tasks asked on each of the last `days` days (UTC dates, oldest first), split into finished,
 *  failed and the rest (in progress or waiting for an answer). `today` is a YYYY-MM-DD date. Reads the task list the API returns (its newest tasks). */
export function weekActivity(
  tasks: readonly Pick<Task, "created_at" | "status">[],
  today: string,
  days = 7,
): DayActivity[] {
  const end = new Date(`${today}T00:00:00Z`);
  const out: DayActivity[] = [];
  for (let i = days - 1; i >= 0; i--) {
    const d = new Date(end);
    d.setUTCDate(end.getUTCDate() - i);
    out.push({ day: d.toISOString().slice(0, 10), finished: 0, failed: 0, other: 0 });
  }
  const byDay = new Map(out.map((x) => [x.day, x]));
  for (const task of tasks) {
    const slot = byDay.get(task.created_at.slice(0, 10));
    if (!slot) continue;
    if (task.status === "completed") slot.finished += 1;
    else if (task.status === "failed") slot.failed += 1;
    else slot.other += 1;
  }
  return out;
}

/** Names of the specialists that worked on a task, or the lead's name when none did yet. */
export function handledBy(task: Pick<Task, "steps">, agents: readonly Agent[]): string[] {
  const name = (key: string) => agents.find((a) => a.key === key)?.name ?? key;
  const specialists = [...new Set(task.steps.filter((s) => s.kind === "specialist").map((s) => s.agent_key))];
  if (specialists.length > 0) return specialists.map(name);
  const lead = agents.find((a) => a.kind === "executive");
  return lead ? [lead.name] : [];
}

/** True while any employee is busy, so the page keeps itself up to date. */
export function rosterIsLive(entries: readonly RosterEntry[]): boolean {
  return entries.some((e) => e.state === "working" || e.state === "next");
}
