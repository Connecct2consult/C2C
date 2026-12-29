import { firstSentence } from "./summary";
import type { Agent, Task, TeamMember } from "./tasks";

/** What each AI employee is doing right now, worked out from the organisation's latest tasks
 *  ("My team"). Only shapes what the page shows: the API decides which tasks a person may see, and
 *  says of a colleague's request only that there is one. */

export const ROSTER_STATES = ["working", "waiting", "next", "done", "idle", "soon"] as const;
export type RosterState = (typeof ROSTER_STATES)[number];

export type RosterEntry = {
  agent: TeamMember;
  state: RosterState;
  /** The person's own request. `outcome`: the result in one sentence, once finished. */
  task: { id: string; title: string; at: string; outcome: string | null } | null;
  /** The state comes from a colleague's request, about which nothing else is known. */
  colleague: boolean;
};

const ACTIVE = new Set(["queued", "running"]);
/** Lower comes first: an employee shows the most pressing thing it is part of. */
const RANK: Record<RosterState, number> = { working: 0, waiting: 1, next: 2, done: 3, idle: 4, soon: 5 };

export type RosterTask = Pick<Task, "id" | "title" | "status" | "created_at" | "finished_at" | "steps"> & { result?: string | null };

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

/** What an employee found, in its own words: the lead from the final answer, a specialist from its
 *  own part of the work. */
function outcomeOf(task: RosterTask, agentKey: string, lead: boolean): string | null {
  if (lead) return firstSentence(task.result);
  return firstSentence(task.steps.filter((s) => s.agent_key === agentKey && s.status === "completed").at(-1)?.output);
}

/** One entry per AI employee: the lead first, then busiest first, then by name. */
export function buildRoster(agents: readonly TeamMember[], tasks: readonly RosterTask[]): RosterEntry[] {
  const newest = [...tasks].sort((a, b) => b.created_at.localeCompare(a.created_at));
  const entries = agents.map((agent): RosterEntry => {
    const lead = agent.kind === "executive";
    if (!agent.ready) return { agent, state: "soon", task: null, colleague: false };
    let best: RosterEntry = { agent, state: "idle", task: null, colleague: false };
    let askedAt = "";
    for (const task of newest) {
      const state = stateIn(task, agent.key, lead);
      if (state && RANK[state] < RANK[best.state]) {
        const outcome = state === "done" ? outcomeOf(task, agent.key, lead) : null;
        best = { agent, state, task: { id: task.id, title: task.title, at: task.finished_at ?? task.created_at, outcome }, colleague: false };
        askedAt = task.created_at;
      }
    }
    const other = agent.colleague;
    // Your own open work or question comes first; then work in progress; then whichever is newer.
    if (other && RANK[best.state] >= RANK.done && (other.state !== "done" || Date.parse(other.asked_at) > (Date.parse(askedAt) || 0))) {
      return { agent, state: other.state, task: null, colleague: true };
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

type Named = Pick<Agent, "key" | "name" | "title" | "kind">;

/** The specialists that worked on a task, or the lead when none did yet. */
export function handledBy<T extends Named>(task: Pick<Task, "steps">, agents: readonly T[]): Pick<T, "key" | "name" | "title">[] {
  const named = (key: string) => agents.find((a) => a.key === key) ?? { key, name: key, title: "" };
  const specialists = [...new Set(task.steps.filter((s) => s.kind === "specialist").map((s) => s.agent_key))];
  if (specialists.length > 0) return specialists.map(named);
  const lead = agents.find((a) => a.kind === "executive");
  return lead ? [lead] : [];
}

/** True while any employee is busy, so the page keeps itself up to date. */
export function rosterIsLive(entries: readonly RosterEntry[]): boolean {
  return entries.some((e) => e.state === "working" || e.state === "next");
}
