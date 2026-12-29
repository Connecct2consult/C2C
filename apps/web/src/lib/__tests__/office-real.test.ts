import { describe, expect, it } from "vitest";
import messages from "../../../messages/en.json";
import { type Fact, HAPPY_MS, type OfficeTask, type Snapshot, buildOffice, movesFor } from "../office/real";
import { mentioned } from "../office/types";

const NOW = Date.parse("2026-12-29T12:00:00Z");
const at = (minute: number) => new Date(NOW - 60 * 60_000 + minute * 60_000).toISOString();
let id = 0;
const ev = (type: string, more: Partial<Fact> = {}): Fact => ({ id: ++id, at: at(id % 50), type, files: [], agents: [], waits: [], ...more });
const task = (events: Fact[], more: Partial<OfficeTask> = {}): OfficeTask => ({
  id: "t1", title: "Sourdough blog", status: "running", simulated: false, created_at: at(0), started_at: at(0), finished_at: null,
  agent: null, waits_for: null, question: null, error: null, events, ...more,
});
const member = (key: string, name: string, more = {}) => ({
  key, name, title: `${key} AI`, description: "", kind: key === "executive" ? "executive" : "specialist", face: name.toLowerCase(), ready: true, renamed: false, finished_this_week: 0, colleague: null, ...more,
});
const team = [
  member("executive", "Adam"), member("business_analyst", "Maya"), member("fpa", "Omar"), member("marketing", "Sarah"), member("finance", "David"),
  member("sales", "Emma", { ready: false }),
];
const words = {
  doing: (key: string, title: string) => `${key}:${title}`, names: (l: string[]) => l.join(" and "),
  link: (x: string) => `/task/${x}`, approvalLink: (x: string) => `/approval/${x}`,
};
const office = (tasks: OfficeTask[], more: Partial<Snapshot> = {}, now = NOW) =>
  buildOffice({ now: at(60), team, tasks, approvals: [], ...more } as Snapshot, now, words);
const get = (o: ReturnType<typeof office>, who: string) => o.workers.find((w) => w.id === who)!;
const keys = (o: ReturnType<typeof office>, who: string) => get(o, who).notes.map((n) => n.key ?? n.text);

const begin = () => [ev("task.started"), ev("step.started", { agent: "executive", position: 0 }), ev("step.completed", { agent: "executive", position: 0 })];
const start = (agent: string, position = 1) => ev("step.started", { agent, position });
const done = (agent: string, position = 1) => ev("step.completed", { agent, position });

describe("the office with real work", () => {
  it("rests when there is nothing to do, and Emma is not there yet", () => {
    const o = office([]);
    expect(o.workers.map((w) => `${w.id}:${w.status}`)).toEqual(["adam:rest", "maya:rest", "omar:rest", "sarah:rest", "david:rest", "emma:rest"]);
    expect(get(o, "emma").soon).toBe(true);
    expect(o.workers.every((w) => w.notes.length === 0)).toBe(true);
  });

  it("tells each real event in a sentence, and leaves out what it has no words for", () => {
    const o = office([task([
      ...begin(), start("marketing"), ev("work.reading", { agent: "marketing", position: 1 }),
      ev("tool.started", { agent: "marketing", tool: "knowledge.search" }), ev("knowledge.found", { agent: "marketing", files: ["Price list", "Brand guide"] }), ev("tool.used", { agent: "marketing", tool: "knowledge.search" }),
      ev("work.using", { agent: "marketing" }), ev("safety.instructions_removed", { agent: "marketing" }),
    ])]);
    expect(get(o, "sarah")).toMatchObject({ status: "work", job: { title: "Sourdough blog", doing: "work:Sourdough blog" } });
    expect(keys(o, "sarah")).toEqual(["given", "reading", "searching", "found", "using"]);
    expect(get(o, "sarah").notes[3].values).toEqual({ count: 2, files: "Price list, Brand guide" });
    expect(get(o, "adam").status).toBe("plan");
    expect(keys(o, "adam")).toEqual(["got", "deciding", "gave"]);
    expect(get(o, "maya").status).toBe("rest");
  });

  it("has words for every sentence it can say", () => {
    const events = [
      ev("task.addressed", { agent: "marketing" }), ev("task.waiting", { agent: "marketing" }), ...begin(), ev("context.notes", { count: 2 }), ev("context.conversation"),
      ev("knowledge.found", { files: ["A"] }), ev("knowledge.found"), ev("plan.shared", { agents: ["finance", "marketing"], waits: [[2, 1]] }), start("finance"), done("finance"),
      start("marketing", 2), ...["work.reading", "work.using", "work.tidying", "knowledge.found", "tool.denied", "tool.error", "tool.limit", "tool.blocked", "approval.requested", "approval.restricted"].map((t) => ev(t, { agent: "marketing" })),
      ...["knowledge.search", "calc.evaluate", "business.summary", "business.records", "reports.latest", "finance.read_records"].map((tool) => ev("tool.started", { agent: "marketing", tool })),
      ev("knowledge.found", { agent: "marketing", files: ["A"] }), ev("task.failed"), ev("task.retry"), ev("task.resumed"), start("marketing", 2), done("marketing", 2),
      start("executive", 3), ev("work.correcting", { agent: "executive" }), ev("task.needs_input"), ev("task.completed"),
    ];
    const o = office([task(events, { status: "completed", finished_at: at(59) }), task([], { id: "t2", status: "queued", waits_for: "t1", agent: "marketing" })], {
      team: team.map((m) => (m.key === "fpa" ? { ...m, colleague: { state: "working", asked_at: at(1) } } : m)) as Snapshot["team"],
    });
    const used = new Set(o.workers.flatMap((w) => w.notes).flatMap((n) => n.key ?? []));
    expect(used.size).toBeGreaterThan(35);
    expect([...used].filter((k) => !(k in messages.office.notes))).toEqual([]);
  });

  it("shows who waits for whom, and hands the work over", () => {
    const shared = ev("plan.shared", { agents: ["finance", "fpa"], waits: [[2, 1]] });
    const before = [...begin(), shared, start("finance")];
    const o = office([task(before)]);
    expect(get(o, "omar")).toMatchObject({ status: "wait", waitsFor: "david", coming: false });
    expect(o.links).toEqual([["david", "omar"]]);
    const fresh = [done("finance"), start("fpa", 2)];
    const next = task([...before, ...fresh]);
    expect(get(office([next]), "omar").status).toBe("work");
    expect(keys(office([next]), "omar")).toEqual(["waiting", "handed", "given"]);
    expect(movesFor(next, new Set(fresh.map((e) => e.id)))).toEqual([
      { type: "handOver", from: "david", to: "adam" }, { type: "finished", by: "david" },
      { type: "handOver", from: "adam", to: "omar" }, { type: "handOver", from: "david", to: "omar" },
    ]);
    expect(movesFor(next, new Set())).toEqual([]);
  });

  it("is happy after finishing, then rests, and the work can be opened", () => {
    const finish = done("marketing");
    const t = task([...begin(), start("marketing"), finish, ev("task.completed")], { status: "completed", finished_at: finish.at });
    const o = office([t], {}, Date.parse(finish.at) + 1000);
    expect(get(o, "sarah")).toMatchObject({ status: "done", progress: 1, finished: { href: "/task/t1" } });
    expect(o.finished).toMatchObject([{ by: "sarah", title: "Sourdough blog" }]);
    expect(get(office([t], {}, Date.parse(finish.at) + HAPPY_MS + 1), "sarah").status).toBe("rest");
  });

  it("says that an employee is searching the files while it is", () => {
    const o = office([task([...begin(), start("marketing"), ev("tool.started", { agent: "marketing", tool: "knowledge.search" })])]);
    expect(get(o, "sarah").job?.doing).toBe("files:Sourdough blog");
  });

  it("does not call finished what only the employee's own part finished", () => {
    const o = office([task([...begin(), start("marketing"), done("marketing"), start("executive", 2)])]);
    expect(get(o, "sarah").finished).toBeNull();
    expect(o.finished).toEqual([]);
    expect(keys(o, "adam").at(-1)).toBe("checking");
  });

  it("says why work stopped, and nobody goes on typing", () => {
    const o = office([task([...begin(), start("marketing"), ev("task.failed")], { status: "failed", error: "Try tomorrow.", finished_at: at(59) })]);
    expect(get(o, "sarah").status).toBe("rest");
    expect(get(o, "sarah").notes.at(-1)).toMatchObject({ key: "stopped", values: { error: "Try tomorrow." } });
    expect(o.finished).toMatchObject([{ failed: true }]);
  });

  it("puts questions with Adam and approvals with whoever asked", () => {
    const approval = { id: "a1", agent_key: "finance", summary: "Mark the report as done", action_label: "Change a status" };
    const o = office([task([...begin(), ev("task.needs_input")], { status: "needs_input", question: "Which bakery?", finished_at: at(59) })], { approvals: [approval] as Snapshot["approvals"] });
    expect(get(o, "adam").status).toBe("ask");
    expect(get(o, "david").status).toBe("ask");
    expect(o.asks.map((a) => `${a.by}:${a.kind}:${a.text}`)).toEqual(["adam:question:Which bakery?", "david:approval:Mark the report as done"]);
  });

  it("keeps a message for a busy employee as next", () => {
    const next = task([ev("task.addressed", { agent: "marketing" }), ev("task.waiting", { agent: "marketing" })], { id: "t2", title: "Add a picture", status: "queued", agent: "marketing", waits_for: "t1" });
    const o = office([task([...begin(), start("marketing")]), next]);
    expect(get(o, "sarah")).toMatchObject({ status: "work", queue: [{ title: "Add a picture" }], job: { title: "Sourdough blog" } });
    expect(keys(o, "sarah").slice(-2)).toEqual(["Add a picture", "later"]);
    expect(keys(o, "adam")).toContain("laterPlan");
  });

  it("says of a colleague's request only that there is one", () => {
    const o = office([], { team: team.map((m) => (m.key === "finance" ? { ...m, colleague: { state: "working", asked_at: at(1) } } : m)) as Snapshot["team"] });
    expect(get(o, "david")).toMatchObject({ status: "work", colleague: true });
    expect(keys(o, "david")).toEqual(["colleague"]);
    expect(o.finished).toEqual([]);
  });

  it("starts again after an interruption without showing two at work", () => {
    const o = office([task([...begin(), start("marketing"), ev("task.resumed"), ev("task.started")])]);
    expect(get(o, "sarah")).toMatchObject({ coming: true, status: "rest" });
  });
});

describe("who a message names", () => {
  const people = office([], { team: team.map((m) => (m.key === "finance" ? { ...m, name: "Sarah Ann" } : m)) as Snapshot["team"] }).workers;
  it.each([
    ["@Sarah write a blog", "sarah", "write a blog"],
    ["please @sarah ann, check this", "david", "please , check this"],
    ["mail sarah@example.com", undefined, "mail sarah@example.com"],
    ["@Sarahs shop", undefined, "@Sarahs shop"],
    ["write a blog", undefined, "write a blog"],
  ])("%s", (text, who, rest) => {
    const m = mentioned(text, people);
    expect([m.to?.id, m.rest]).toEqual([who, rest]);
  });
});
