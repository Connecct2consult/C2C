import type { Person } from "@/lib/faces";
import type { ApiSchemas } from "@/lib/types";
import type { Ask, Finished, Note, NoteValues, OfficeEvent, OfficeState, Worker } from "./types";

/** Turns what the API recorded into the live office: who is doing what, and each real event as one
 *  short sentence (words in messages: office.notes). Nothing is guessed: no event, no line. */

export type Snapshot = ApiSchemas["OfficeOut"];
export type OfficeTask = ApiSchemas["OfficeTask"];
export type Fact = ApiSchemas["EventFacts"];
export type Words = {
  /** "looking in your files for "Price check"" */
  doing: (key: "work" | "files" | "colleague" | "colleagueTitle", title: string) => string;
  names: (list: string[]) => string;
  link: (taskId: string) => string;
  approvalLink: (id: string) => string;
};

/** Every employee has its own desk, also with another name or face. */
export const DESKS: Record<string, Person> = {
  executive: "adam", business_analyst: "maya", fpa: "omar", marketing: "sarah", finance: "david", sales: "emma",
};
const ORDER = ["executive", "business_analyst", "fpa", "marketing", "finance", "sales"];
const LEAD = "executive";
/** A finished employee looks happy this long, then rests. */
export const HAPPY_MS = 10 * 60_000;
const MAX_NOTES = 60;
const MAX_FINISHED = 6;
const OPEN = new Set(["queued", "running"]);
/** One sentence per tool, as it starts. What a file search found and an approval have their own events. */
const TOOL_NOTES: Record<string, string> = {
  "knowledge.search": "searching",   "calc.evaluate": "calculated", "business.summary": "counted", "business.records": "records", "reports.latest": "report", "finance.read_records": "finance",
};
const TOOL_PROBLEMS: Record<string, string> = {
  "tool.denied": "denied", "tool.error": "toolError", "tool.limit": "toolLimit", "tool.blocked": "blocked", "approval.restricted": "restricted",
};

type Part = {
  state: "coming" | "wait" | "work" | "done" | "stopped";
  waitsFor: string | null;
  at: number;
  searching: boolean;
  steps: number;
};
type Note1 = Omit<Note, "id" | "at">;

/** What one employee's part of a request looks like now. */
function partOf(task: OfficeTask, key: string): Part | null {
  const shared = task.events.findLast((e) => e.type === "plan.shared");
  const place = (shared?.agents.indexOf(key) ?? -1) + 1;
  const own = task.events.filter((e) => e.agent === key && (key === LEAD || e.position !== 0));
  if (own.length === 0 && place === 0) return null;
  const finishedParts = new Set(task.events.filter((e) => e.type === "step.completed").map((e) => e.agent));
  let state: Part["state"] = "coming";
  for (const e of task.events) {
    // A new run starts unfinished steps again.
    if (e.type === "task.started" && state === "work") state = "coming";
    if (e.agent !== key) continue;
    if (e.type === "step.started") state = "work";
    if (e.type === "step.completed") state = "done";
  }
  const first = (shared?.waits ?? [])
    .filter(([then]) => then === place)
    .map(([, dep]) => shared!.agents[dep - 1])
    .find((k) => k && !finishedParts.has(k));
  if (state === "coming" && first) state = "wait";
  if (!OPEN.has(task.status) && state !== "done") state = "stopped";
  const last = own.at(-1) ?? shared!;
  return { state, waitsFor: state === "wait" ? first! : null, at: Date.parse(last.at), searching: last.type === "tool.started" && last.tool === "knowledge.search", steps: own.length };
}

export function buildOffice(snap: Snapshot, now: number, words: Words): OfficeState {
  const team = new Map(snap.team.filter((m) => DESKS[m.key]).map((m) => [m.key, m]));
  const keys = ORDER.filter((k) => team.has(k));
  const name = (key: string | null | undefined) => team.get(key ?? "")?.name ?? "";
  const desk = (key: string) => DESKS[key];
  const lead = name(LEAD);

  const asks: Ask[] = [
    ...snap.tasks
      .filter((x) => x.status === "needs_input" && x.question)
      .map((x): Ask => ({ id: x.id, by: "adam", kind: "question", text: x.question!, title: x.title, href: words.link(x.id) })),
    ...snap.approvals.map((a): Ask => ({
      id: a.id, by: DESKS[a.agent_key ?? ""] ?? "adam", kind: "approval", text: a.summary, title: a.action_label, href: words.approvalLink(a.id),
    })),
  ];

  const finished: Finished[] = snap.tasks
    .filter((x) => (x.status === "completed" || x.status === "failed") && x.finished_at)
    .filter((x) => new Date(x.finished_at!).toDateString() === new Date(now).toDateString())
    .map((x): Finished => {
      const did = x.events.find((e) => e.type === "step.completed" && e.agent && e.agent !== LEAD && DESKS[e.agent])?.agent;
      return {
        id: x.id, by: did ? desk(did) : "adam", title: x.title, at: Date.parse(x.finished_at!), href: words.link(x.id),
        failed: x.status === "failed" || undefined, simulated: x.simulated || undefined,
      };
    })
    .sort((a, b) => b.at - a.at);

  const workers = keys.map((key): Worker => {
    const m = team.get(key)!;
    const id = desk(key);
    const mine = asks.filter((a) => a.by === id);
    const base: Worker = {
      id, face: m.face, name: m.name, title: m.title, status: "rest", coming: false, soon: !m.ready || undefined,
      job: null, progress: 0, notes: [], queue: [], finished: null, waitsFor: null,
    };
    if (!m.ready) return base;
    const withColleague = m.colleague?.state === "working";
    const colleagueNote: Note = { id: `c${m.colleague?.asked_at}`, at: Date.parse(m.colleague?.asked_at ?? "") || now, key: "colleague" };

    if (key === LEAD) {
      const busy = snap.tasks.some((x) => OPEN.has(x.status) && !x.waits_for);
      const notes = snap.tasks.flatMap((x) => leadNotes(x, name, words)).sort((a, b) => a.at - b.at);
      if (withColleague) notes.push(colleagueNote);
      return {
        ...base,
        status: busy || withColleague ? "plan" : mine.length ? "ask" : "rest",
        colleague: (!busy && withColleague) || undefined,
        notes: notes.slice(-MAX_NOTES),
      };
    }

    const rank = { work: 0, wait: 1, coming: 2, done: 3, stopped: 3 };
    const parts = snap.tasks
      .filter((x) => !x.waits_for)
      .flatMap((task) => {
        const part = partOf(task, key);
        return part ? [{ task, part }] : [];
      })
      .sort((a, b) => rank[a.part.state] - rank[b.part.state] || b.part.at - a.part.at);
    const top = parts[0];
    const queued = snap.tasks.filter((x) => x.waits_for && x.agent === key);
    const queue = queued.map((x) => ({ title: x.title }));
    const later = queued.flatMap((x): Note[] => [
      { id: `${x.id}m`, at: Date.parse(x.created_at), mine: true, text: x.title },
      { id: `${x.id}l`, at: Date.parse(x.created_at), key: "later" },
    ]);
    const open = top && top.part.state !== "done" && top.part.state !== "stopped";
    if (withColleague && !open) {
      return { ...base, status: "work", colleague: true, job: { title: words.doing("colleagueTitle", ""), doing: words.doing("colleague", "") }, progress: 0.5, notes: [colleagueNote, ...later], queue };
    }
    if (!top) return { ...base, status: mine.length ? "ask" : "rest", notes: later, queue };

    const { task, part } = top;
    const ready = task.status === "completed" && part.state === "done";
    const happy = part.state === "done" && now - part.at < HAPPY_MS;
    return {
      ...base,
      status: part.state === "work" ? "work" : part.state === "wait" ? "wait" : part.state === "coming" ? "rest" : mine.length ? "ask" : happy ? "done" : "rest",
      coming: part.state === "coming",
      job: { title: task.title, doing: words.doing(part.searching ? "files" : "work", task.title) },
      // Fuller with every step really taken; full only when the part is done.
      progress: part.state === "done" ? 1 : part.steps / (part.steps + 2),
      notes: [...ownNotes(task, key, name, lead), ...later].slice(-MAX_NOTES),
      queue,
      finished: ready ? (finished.find((f) => f.id === task.id) ?? null) : null,
      waitsFor: part.waitsFor ? (DESKS[part.waitsFor] ?? null) : null,
    };
  });

  const links = snap.tasks
    .filter((x) => OPEN.has(x.status))
    .flatMap((x) => x.events.filter((e) => e.type === "plan.shared"))
    .flatMap((e) => e.waits.map(([then, dep]) => [DESKS[e.agents[dep - 1]], DESKS[e.agents[then - 1]]] as const))
    .filter(([a, b], i, all) => a && b && all.findIndex(([x, y]) => x === a && y === b) === i);
  return { workers, finished: finished.slice(0, MAX_FINISHED), asks, links };
}

const line = (e: Fact, n: Note1, part = ""): Note => ({ ...n, id: `${e.id}${part}`, at: Date.parse(e.at) });

/** A specialist's own steps on one request. */
function ownNotes(task: OfficeTask, key: string, name: (k?: string | null) => string, lead: string): Note[] {
  const shared = task.events.findLast((e) => e.type === "plan.shared");
  const place = (shared?.agents.indexOf(key) ?? -1) + 1;
  const deps = (shared?.waits ?? []).filter(([then]) => then === place).map(([, dep]) => name(shared!.agents[dep - 1]));
  let started = false;
  return task.events.flatMap((e): Note[] => {
    if (e.type === "plan.shared" && deps.length) return [line(e, { key: "waiting", values: { name: deps.join(", ") } })];
    if (e.type === "task.addressed" && e.agent === key) return [line(e, { mine: true, text: task.title })];
    if (e.type === "task.failed") return started ? [line(e, { key: "stopped", values: { error: task.error ?? "" } })] : [];
    if (e.agent !== key) return [];
    switch (e.type) {
      case "step.started": {
        const again = started;
        started = true;
        if (again) return [line(e, { key: "again" })];
        return deps.length ? [line(e, { key: "handed", values: { name: deps.join(", ") } }, "h"), line(e, { key: "given", values: { lead } })] : [line(e, { key: "given", values: { lead } })];
      }
      case "work.reading": return [line(e, { key: "reading" })];
      case "work.using": return [line(e, { key: "using" })];
      case "work.tidying": return [line(e, { key: "tidying" })];
      case "knowledge.found": return [line(e, filesNote(e, "found"))];
      case "tool.started": return TOOL_NOTES[e.tool ?? ""] ? [line(e, { key: TOOL_NOTES[e.tool!] })] : [];
      case "approval.requested": return [line(e, { key: "approval" })];
      case "step.completed": return [line(e, { key: "sent", values: { lead } })];
      default: return TOOL_PROBLEMS[e.type] ? [line(e, { key: TOOL_PROBLEMS[e.type] })] : [];
    }
  });
}

const filesNote = (e: Fact, key: "found" | "opened"): Note1 =>
  e.files.length ? { key, values: { count: e.files.length, files: e.files.join(", ") } } : { key: `${key}None` };

/** What the Executive AI did with one request. */
function leadNotes(task: OfficeTask, name: (k?: string | null) => string, words: Words): Note[] {
  const { title } = task;
  return task.events.flatMap((e): Note[] => {
    const v = (values: NoteValues) => ({ title, ...values });
    const who = name(e.agent);
    switch (e.type) {
      case "task.addressed": return who ? [line(e, { key: "chosen", mine: true, values: v({ name: who }) })] : [];
      case "task.waiting": return who ? [line(e, { key: "laterPlan", values: v({ name: who }) })] : [];
      case "task.started": return [line(e, { key: "got", values: v({}) })];
      case "task.retry": return [line(e, { key: "retry", mine: true, values: v({}) })];
      case "task.resumed": return [line(e, { key: "resumed", values: v({}) })];
      case "context.notes": return [line(e, { key: "savedNotes", values: { count: e.count ?? 0 } })];
      case "context.conversation": return [line(e, { key: "earlier" })];
      case "knowledge.found": return e.agent ? [] : [line(e, filesNote(e, "opened"))];
      case "plan.shared": return [line(e, { key: "shared", values: { names: words.names(e.agents.map(name).filter(Boolean)) } })];
      case "step.started":
        if (e.agent !== LEAD) return who ? [line(e, { key: "gave", values: v({ name: who }) })] : [];
        return [line(e, { key: e.position === 0 ? "deciding" : "checking" })];
      case "step.completed": return e.agent !== LEAD && who ? [line(e, { key: "received", values: { name: who } })] : [];
      case "work.correcting": return [line(e, { key: "correcting" })];
      case "task.needs_input": return [line(e, { key: "asked", values: v({}) })];
      case "task.completed": return [line(e, { key: "ready", values: v({}) })];
      case "task.failed": return [line(e, { key: "failed", values: v({ error: task.error ?? "" }) })];
      default: return [];
    }
  });
}

/** What moves in the office when these events have just happened: work travels along the cables. */
export function movesFor(task: OfficeTask, fresh: ReadonlySet<number>): OfficeEvent[] {
  const shared = task.events.findLast((e) => e.type === "plan.shared");
  return task.events
    .filter((e) => fresh.has(e.id) && e.agent && e.agent !== LEAD && DESKS[e.agent])
    .flatMap((e): OfficeEvent[] => {
      const to = DESKS[e.agent!];
      if (e.type === "step.completed") return [{ type: "handOver", from: to, to: "adam" }, { type: "finished", by: to }];
      if (e.type !== "step.started") return [];
      const place = (shared?.agents.indexOf(e.agent!) ?? -1) + 1;
      const from = (shared?.waits ?? []).filter(([then]) => then === place).map(([, dep]) => DESKS[shared!.agents[dep - 1]]).filter(Boolean);
      return [{ type: "handOver", from: "adam", to }, ...from.map((f): OfficeEvent => ({ type: "handOver", from: f, to }))];
    });
}
