import type { Person } from "@/lib/faces";
import { DESKS, type Fact, type OfficeTask, type Snapshot, type Words, buildOffice, movesFor } from "./real";
import { type Ask, type Finished, type OfficeEvent, type OfficeSource, type OfficeState, type Sent, mentioned } from "./types";

/** Follows the real work of the AI team: one read of the office, then the live progress of each
 *  running request, and now and then a new read for what has no stream (approvals, colleagues).
 *  Everything stops while the tab is hidden, so the free server can sleep. */

type Answered = { error?: string };
export type Actions = {
  send: (text: string, agent?: string, follows?: string) => Promise<Answered>;
  reply: (taskId: string, answer: string) => Promise<Answered>;
  decide: (approvalId: string, approve: boolean) => Promise<Answered>;
};
export type StreamHandlers = { event: (e: Fact) => void; done: () => void; lost: () => void };
export type Deps = {
  load: () => Promise<Snapshot>;
  stream: (taskId: string, after: number, on: StreamHandlers) => () => void;
  actions: Actions;
  hidden: () => boolean;
  onVisible: (fn: () => void) => () => void;
};

/** A browser keeps only about six connections to one site. */
const MAX_STREAMS = 3;
const BUSY_MS = 15_000;
const CALM_MS = 60_000;
const RETRY_MS = 5_000;
/** Work handed over longer ago than this is shown as done, not played again. */
const JUST_NOW_MS = 20_000;
const isOpen = (t: OfficeTask) => t.status === "queued" || t.status === "running";

export class LiveWork implements OfficeSource {
  private snap: Snapshot;
  private state: OfficeState;
  private stale = false;
  /** The server's clock minus this device's. */
  private skew = 0;
  private streams = new Map<string, () => void>();
  private changed = new Set<() => void>();
  private events = new Set<(e: OfficeEvent) => void>();
  private timer: ReturnType<typeof setTimeout> | undefined;
  private running = false;
  private loading = false;
  private again = false;
  /** After opening or coming back, what already happened is not played again. */
  private quiet = true;
  private misses = 0;

  constructor(first: Snapshot, private words: Words, private deps: Deps) {
    this.snap = first;
    this.state = buildOffice(first, Date.parse(first.now), words);
  }

  getState = () => this.state;
  subscribe = (fn: () => void) => {
    this.changed.add(fn);
    return () => void this.changed.delete(fn);
  };
  onEvent = (fn: (e: OfficeEvent) => void) => {
    this.events.add(fn);
    return () => void this.events.delete(fn);
  };

  start = () => {
    this.running = true;
    const undo = this.deps.onVisible(() => (this.deps.hidden() ? this.pause() : this.resume()));
    if (!this.deps.hidden()) this.resume();
    return () => {
      undo();
      this.running = false;
      this.pause();
    };
  };

  async send(text: string, to?: Person, about?: Finished | null): Promise<Sent> {
    const team = this.state.workers.filter((w) => !w.soon);
    const named = mentioned(text, team);
    const who = named.to?.id ?? to ?? "adam";
    const agent = who === "adam" ? undefined : this.keyOf(who);
    const follows = about && !named.to ? String(about.id) : undefined;
    const { error } = await this.deps.actions.send(named.to ? named.rest : text, agent, follows);
    if (error) return { error };
    void this.refresh();
    return { to: who };
  }

  async answer(ask: Ask, answer: string | boolean) {
    const { reply, decide } = this.deps.actions;
    const { error } = typeof answer === "boolean" ? await decide(ask.id, answer) : await reply(ask.id, answer);
    // Also after a problem: somebody else may have answered it already.
    void this.refresh();
    return error;
  }

  private keyOf = (who: Person) => this.snap.team.find((m) => DESKS[m.key] === who)?.key;
  private watching = () => this.running && !this.deps.hidden();

  private resume() {
    this.quiet = true;
    void this.refresh();
  }
  private pause() {
    clearTimeout(this.timer);
    for (const close of this.streams.values()) close();
    this.streams.clear();
  }

  private async refresh() {
    if (!this.watching()) return;
    if (this.loading) {
      this.again = true;
      return;
    }
    this.loading = true;
    clearTimeout(this.timer);
    try {
      const next = await this.deps.load();
      this.misses = 0;
      this.stale = false;
      this.take(next);
    } catch {
      this.misses++;
      this.stale = true;
      this.publish();
    }
    this.loading = false;
    if (!this.watching()) return this.pause();
    if (this.again) {
      this.again = false;
      return void this.refresh();
    }
    this.follow();
    const wait = this.stale ? Math.min(CALM_MS, RETRY_MS * 2 ** (this.misses - 1)) : this.snap.tasks.some(isOpen) ? BUSY_MS : CALM_MS;
    this.timer = setTimeout(() => void this.refresh(), wait);
  }

  /** A new read of the office. A step that came on a stream meanwhile is kept. */
  private take(next: Snapshot) {
    const now = Date.parse(next.now);
    this.skew = now - Date.now();
    const before = new Map(this.snap.tasks.map((t) => [t.id, t]));
    const moves: OfficeEvent[] = [];
    const tasks = next.tasks.map((t) => {
      const old = before.get(t.id)?.events ?? [];
      const known = new Set(old.map((e) => e.id));
      const all = new Map([...old, ...t.events].map((e) => [e.id, e]));
      const merged = { ...t, events: [...all.values()].sort((a, b) => a.id - b.id) };
      const fresh = t.events.filter((e) => !known.has(e.id) && now - Date.parse(e.at) < JUST_NOW_MS);
      if (!this.quiet) moves.push(...movesFor(merged, new Set(fresh.map((e) => e.id))));
      return merged;
    });
    const still = new Set(tasks.filter(isOpen).map((t) => t.id));
    const ended = this.snap.tasks.some((t) => isOpen(t) && !still.has(t.id));
    this.quiet = false;
    this.snap = { ...next, tasks };
    this.publish();
    for (const e of moves) this.emit(e);
    if (ended) this.emit({ type: "settled" });
  }

  /** Opens the live progress of the running requests, and closes what is over. */
  private follow() {
    const open = new Set(this.snap.tasks.filter(isOpen).map((t) => t.id));
    const wanted = this.snap.tasks.filter((t) => open.has(t.id) && !(t.waits_for && open.has(t.waits_for))).slice(0, MAX_STREAMS);
    for (const [id, close] of this.streams) {
      if (wanted.some((t) => t.id === id)) continue;
      close();
      this.streams.delete(id);
    }
    for (const { id, events } of wanted) {
      if (this.streams.has(id)) continue;
      const end = () => {
        this.streams.get(id)?.();
        this.streams.delete(id);
      };
      this.streams.set(
        id,
        this.deps.stream(id, events.at(-1)?.id ?? 0, {
          event: (e) => this.add(id, e),
          done: () => {
            end();
            void this.refresh();
          },
          lost: end, // the next read opens it again
        }),
      );
    }
  }

  private add(taskId: string, e: Fact) {
    const task = this.snap.tasks.find((t) => t.id === taskId);
    if (!task || task.events.some((x) => x.id === e.id)) return;
    const began = e.type === "task.started" ? { status: "running", waits_for: null } : {};
    const next = { ...task, ...began, events: [...task.events, e] };
    this.snap = { ...this.snap, tasks: this.snap.tasks.map((t) => (t.id === taskId ? next : t)) };
    this.publish();
    for (const move of movesFor(next, new Set([e.id]))) this.emit(move);
  }

  private publish() {
    const state = buildOffice(this.snap, Date.now() + this.skew, this.words);
    this.state = this.stale ? { ...state, stale: true } : state;
    for (const fn of this.changed) fn();
  }
  private emit(e: OfficeEvent) {
    for (const fn of this.events) fn(e);
  }
}
