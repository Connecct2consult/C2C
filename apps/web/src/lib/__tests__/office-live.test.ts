import { beforeEach, describe, expect, it, vi } from "vitest";
import { type Actions, LiveWork, type StreamHandlers } from "../office/live";
import type { Fact, OfficeTask, Snapshot } from "../office/real";
import type { OfficeEvent } from "../office/types";

let id = 0;
let hidden = false;
let wake: () => void = () => {};
const at = () => new Date(Date.now()).toISOString();
const ev = (type: string, more: Partial<Fact> = {}): Fact => ({ id: ++id, at: at(), type, files: [], agents: [], waits: [], ...more });
const task = (tid: string, more: Partial<OfficeTask> = {}): OfficeTask => ({
  id: tid, title: tid, status: "running", simulated: false, created_at: at(), started_at: at(), finished_at: null, agent: null, waits_for: null, question: null, error: null, events: [ev("task.started")], ...more,
});
const team = ["executive:Adam", "marketing:Sarah", "finance:David"].map((x) => {
  const [key, name] = x.split(":");
  return { key, name, title: "", description: "", kind: key === "executive" ? "executive" : "specialist", face: name.toLowerCase(), ready: true, renamed: false, finished_this_week: 0, colleague: null };
});
const snap = (...tasks: OfficeTask[]) => ({ now: at(), team, tasks, approvals: [] }) as unknown as Snapshot;
const words = { doing: (k: string, t: string) => `${k}:${t}`, names: (l: string[]) => l.join(), link: (x: string) => `/t/${x}`, approvalLink: (x: string) => `/a/${x}` };

function setup(first: Snapshot) {
  let next: Snapshot | Error = first;
  const streams = new Map<string, StreamHandlers & { after: number }>();
  const calls: unknown[][] = [];
  const actions: Actions = {
    send: async (...a) => (calls.push(["send", ...a]), {}),
    reply: async (...a) => (calls.push(["reply", ...a]), {}),
    decide: async (...a) => (calls.push(["decide", ...a]), { error: "No longer waiting" }),
  };
  const load = vi.fn(async () => {
    if (next instanceof Error) throw next;
    return next;
  });
  const live = new LiveWork(first, words, {
    load,
    stream: (tid, after, on) => {
      streams.set(tid, { ...on, after });
      return () => void streams.delete(tid);
    },
    actions,
    hidden: () => hidden,
    onVisible: (fn) => {
      wake = fn;
      return () => {};
    },
  });
  const events: OfficeEvent[] = [];
  live.onEvent((e) => events.push(e));
  const who = (p: string) => live.getState().workers.find((w) => w.id === p)!;
  return { live, load, streams, calls, events, who, now: (s: Snapshot | Error) => (next = s) };
}
const settle = () => vi.advanceTimersByTimeAsync(0);

describe("following real work", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    hidden = false;
  });

  it("moves with each streamed event, once", async () => {
    const t = task("blog");
    const o = setup(snap(t));
    o.live.start();
    await settle();
    expect(o.streams.get("blog")!.after).toBe(t.events[0].id);
    const e = ev("step.started", { agent: "marketing", position: 1 });
    o.streams.get("blog")!.event(e);
    o.streams.get("blog")!.event(e);
    expect(o.who("sarah").status).toBe("work");
    expect(o.who("sarah").notes).toHaveLength(1);
    expect(o.events).toEqual([{ type: "handOver", from: "adam", to: "sarah" }]);
  });

  it("does not replay old work when it opens", async () => {
    const o = setup(snap(task("blog", { events: [ev("task.started"), ev("step.started", { agent: "marketing", position: 1 })] })));
    o.live.start();
    await settle();
    expect(o.events).toEqual([]);
  });

  it("reads the office again when a request ends, tells the page, and keeps streamed steps", async () => {
    const t = task("blog");
    const o = setup(snap(t));
    o.live.start();
    await settle();
    const e = ev("step.started", { agent: "marketing", position: 1 });
    const stream = o.streams.get("blog")!;
    stream.event(e);
    o.now(snap(t)); // an answer that left before the last step
    await vi.advanceTimersByTimeAsync(16_000);
    expect(o.who("sarah").status).toBe("work");
    const done = ev("step.completed", { agent: "marketing", position: 1 });
    o.now(snap({ ...t, status: "completed", finished_at: at(), events: [...t.events, e, done] }));
    stream.event(done);
    stream.done();
    await settle();
    expect(o.streams.size).toBe(0);
    expect(o.events.at(-1)).toEqual({ type: "settled" });
    expect(o.events.filter((x) => x.type === "finished")).toHaveLength(1);
    expect(o.live.getState().finished).toHaveLength(1);
  });

  it("follows at most three requests, and one that waits only after the first ended", async () => {
    const o = setup(snap(task("a"), task("b", { status: "queued", waits_for: "a", agent: "marketing" }), task("c"), task("d"), task("e")));
    o.live.start();
    await settle();
    expect([...o.streams.keys()]).toEqual(["a", "c", "d"]);
    o.now(snap(task("b", { status: "queued", waits_for: "a", agent: "marketing" })));
    o.streams.get("a")!.done();
    await settle();
    expect([...o.streams.keys()]).toEqual(["b"]);
    o.streams.get("b")!.event(ev("task.started"));
    o.streams.get("b")!.event(ev("step.started", { agent: "marketing", position: 1 }));
    expect(o.who("sarah").status).toBe("work");
  });

  it("is quiet while the tab is hidden, and catches up without replaying", async () => {
    const t = task("blog");
    const o = setup(snap(t));
    o.live.start();
    await settle();
    hidden = true;
    wake();
    expect(o.streams.size).toBe(0);
    const calls = o.load.mock.calls.length;
    await vi.advanceTimersByTimeAsync(10 * 60_000);
    expect(o.load).toHaveBeenCalledTimes(calls);
    o.now(snap({ ...t, events: [...t.events, ev("step.started", { agent: "marketing", position: 1 })] }));
    hidden = false;
    wake();
    await settle();
    expect(o.who("sarah").status).toBe("work");
    expect(o.events).toEqual([]);
    expect(o.streams.size).toBe(1);
  });

  it("keeps the last state when it cannot be read, says so, and tries again", async () => {
    const o = setup(snap(task("blog")));
    o.now(new Error("offline"));
    o.live.start();
    await settle();
    expect(o.live.getState().stale).toBe(true);
    expect(o.who("adam").status).toBe("plan");
    o.now(snap());
    await vi.advanceTimersByTimeAsync(10_000);
    expect(o.live.getState().stale).toBeFalsy();
  });

  it("stops when it is closed", async () => {
    const o = setup(snap(task("blog")));
    const stop = o.live.start();
    await settle();
    stop();
    const calls = o.load.mock.calls.length;
    await vi.advanceTimersByTimeAsync(300_000);
    expect(o.load).toHaveBeenCalledTimes(calls);
    expect(o.streams.size).toBe(0);
  });

  it("sends a message to who is named, or to Adam to choose", async () => {
    const o = setup(snap());
    expect(await o.live.send("Write a blog")).toEqual({ to: "adam" });
    expect(await o.live.send("@David check my costs", "sarah")).toEqual({ to: "david" });
    expect(await o.live.send("Make it shorter", "sarah", { id: "blog", by: "sarah", title: "Blog", at: 0 })).toEqual({ to: "sarah" });
    expect(await o.live.send("Write a blog", "adam")).toEqual({ to: "adam" });
    expect(o.calls).toEqual([
      ["send", "Write a blog", undefined, undefined],
      ["send", "check my costs", "finance", undefined],
      ["send", "Make it shorter", "marketing", "blog"],
      ["send", "Write a blog", undefined, undefined],
    ]);
  });

  it("answers questions and approvals, and passes a problem on", async () => {
    const o = setup(snap());
    const ask = { id: "q", by: "adam", text: "", title: "" } as const;
    expect(await o.live.answer({ ...ask, kind: "question" }, "The one on Elm")).toBeUndefined();
    expect(await o.live.answer({ ...ask, kind: "approval" }, false)).toBe("No longer waiting");
    expect(o.calls).toEqual([["reply", "q", "The one on Elm"], ["decide", "q", false]]);
  });
});
