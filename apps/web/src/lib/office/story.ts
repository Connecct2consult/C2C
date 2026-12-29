import type { Person } from "@/lib/faces";
import type { Finished, Note, OfficeEvent, OfficeSource, OfficeState, Worker } from "./types";

/** A made-up working day, for the example on the website. It repeats by itself, uses no real data
 *  and calls no server. The dashboard shows real work instead (live.ts). */

type Job = { title: string; doing: string; steps: readonly string[]; result: string; question?: string };
export type StoryWords = {
  workers: Record<Person, { name: string; title: string; jobs: Job[] }>;
  finished: { by: string; title: string; result: string }[];
  /** The answer the made-up owner gives to a question. */
  yes: string;
};

const TEAM = ["adam", "maya", "omar", "sarah", "david", "emma"] as const;
/** Not built yet, so it does not work here either. */
const SOON: Person = "emma";
/** Omar needs David's numbers first. */
const NEEDS_FIRST: Partial<Record<Person, Person>> = { omar: "david" };
const LINKS = Object.entries(NEEDS_FIRST).map(([then, first]) => [first, then as Person] as const);
/** Steps already done when the office opens. */
const OPENING: Partial<Record<Person, number>> = { sarah: 3, david: 2, maya: 2 };
const ASK_AFTER = 2;
const ANSWER_AFTER = 9;
const TICK_MS = 250;
const MAX_NOTES = 40;

type Run = { due: number; step: number; answered: boolean; round: number; job: Job | null };

export class OfficeStory implements OfficeSource {
  private state: OfficeState;
  private runs = new Map<Person, Run>();
  private clock = 0;
  private lastId = 0;
  private changed = new Set<() => void>();
  private events = new Set<(e: OfficeEvent) => void>();
  private random: () => number;
  private now: () => number;
  private lead: string;

  constructor(private words: StoryWords, { random = Math.random, now = Date.now } = {}) {
    this.random = random;
    this.now = now;
    this.lead = words.workers.adam.name;
    const given = Object.keys(OPENING) as Person[];
    const workers = TEAM.map((id): Worker => {
      const { name, title, jobs } = words.workers[id];
      const base: Worker = { id, face: id, name, title, status: "rest", coming: false, job: null, progress: 0, notes: [], queue: [], finished: null, waitsFor: null };
      const step = OPENING[id] ?? 0;
      const job = OPENING[id] === undefined ? null : jobs[0];
      this.runs.set(id, { due: 2 + random() * 2, step, answered: false, round: 0, job });
      if (id === SOON) return { ...base, soon: true };
      if (id === "adam") {
        const gave = given.map((g) => this.note({ key: "gave", values: { title: words.workers[g].jobs[0].title, name: words.workers[g].name } }));
        return { ...base, status: "plan", notes: [this.note({ key: "planRead" }), this.note({ key: "planSplit" }), ...gave] };
      }
      const first = NEEDS_FIRST[id];
      if (first || !job) return { ...base, status: "wait", waitsFor: first ?? null, notes: [this.waiting(first!)] };
      const notes = [this.note({ key: "given", values: { lead: this.lead } }), ...job.steps.slice(0, step).map((text) => this.note({ text }))];
      return { ...base, job, status: "work", progress: step / (job.steps.length + 1), notes };
    });
    const finished = words.finished.map((f): Finished => ({ id: ++this.lastId, by: f.by as Person, title: f.title, result: f.result, at: now() }));
    this.state = { workers, finished, asks: [], links: LINKS };
    for (const id of given) if (this.asksNow(id)) this.ask(id);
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
  /** The day goes on while the tab is in view. */
  start = () => {
    const timer = window.setInterval(() => {
      if (!document.hidden) this.advance(TICK_MS / 1000);
    }, TICK_MS);
    return () => window.clearInterval(timer);
  };

  /** Moves the day on by some seconds. */
  advance(seconds: number) {
    this.clock += seconds;
    for (const id of TEAM) {
      if (id === "adam" || id === SOON || this.clock < this.run(id).due) continue;
      this.next(id);
    }
  }

  private next(id: Person) {
    const w = this.worker(id);
    const run = this.run(id);
    if (w.coming) {
      run.due = this.clock + 0.6;
      this.patch(id, { coming: false, status: "work", waitsFor: null });
    } else if (w.status === "ask") {
      Object.assign(run, { answered: true, due: this.clock + 1 });
      this.set({ ...this.state, asks: this.state.asks.filter((a) => a.by !== id) });
      this.patch(id, { status: "work" });
      this.log(id, { text: this.words.yes, mine: true });
    } else if (w.status === "work" && run.job) {
      if (this.asksNow(id)) this.ask(id);
      else if (run.step < run.job.steps.length) {
        const text = run.job.steps[run.step++];
        run.due = this.clock + 3 + this.random() * 2.2;
        this.patch(id, { progress: run.step / (run.job.steps.length + 1) });
        this.log(id, { text });
      } else this.finish(id, run.job);
    } else if (w.status === "done") {
      run.due = this.clock + 7;
      this.patch(id, { status: "rest" });
    } else if (w.status === "rest") {
      const first = NEEDS_FIRST[id];
      if (first) {
        const other = this.worker(first);
        if (other.status === "work" || other.coming) {
          this.patch(id, { status: "wait", waitsFor: first, job: null, finished: null, notes: [this.waiting(first)] });
        }
      } else {
        const { jobs } = this.words.workers[id];
        const job = jobs[++run.round % jobs.length];
        this.begin(id, job, { key: "given", values: { lead: this.lead } });
        this.log("adam", { key: "gave", values: { title: job.title, name: w.name } });
        this.emit({ type: "handOver", from: "adam", to: id });
      }
    }
  }

  private asksNow(id: Person) {
    const run = this.run(id);
    return run.job?.question !== undefined && run.step === ASK_AFTER && !run.answered;
  }

  private ask(id: Person) {
    const { job } = this.run(id);
    this.run(id).due = this.clock + ANSWER_AFTER;
    this.set({ ...this.state, asks: [...this.state.asks, { id, by: id, kind: "question", text: job!.question!, title: job!.title }] });
    this.patch(id, { status: "ask" });
    this.log(id, { text: job!.question });
  }

  private begin(id: Person, job: Job, why: Omit<Note, "id" | "at">) {
    Object.assign(this.run(id), { due: this.clock + 1.7, step: 0, answered: false, job });
    this.patch(id, { job, coming: true, status: "rest", progress: 0, finished: null, notes: [this.note(why)] });
  }

  private finish(id: Person, job: Job) {
    const { name } = this.worker(id);
    const finished: Finished = { id: ++this.lastId, by: id, title: job.title, result: job.result, at: this.now() };
    this.run(id).due = this.clock + 6;
    this.patch(id, { status: "done", progress: 1, finished });
    this.log(id, { key: "sent", values: { lead: this.lead } });
    this.log("adam", { key: "checked", values: { name, title: job.title } });
    this.set({ ...this.state, finished: [finished, ...this.state.finished].slice(0, 5) });
    this.emit({ type: "handOver", from: id, to: "adam" });
    this.emit({ type: "finished", by: id });
    const waiting = this.state.workers.find((w) => w.status === "wait" && w.waitsFor === id);
    if (waiting) {
      this.begin(waiting.id, this.words.workers[waiting.id].jobs[0], { key: "handed", values: { name } });
      this.emit({ type: "handOver", from: id, to: waiting.id });
    }
  }

  private waiting = (first: Person) => this.note({ key: "waiting", values: { name: this.words.workers[first].name } });
  private note = (n: Omit<Note, "id" | "at">): Note => ({ ...n, id: ++this.lastId, at: this.now() });
  private worker = (id: Person) => this.state.workers.find((w) => w.id === id)!;
  private run = (id: Person) => this.runs.get(id)!;
  private emit(e: OfficeEvent) {
    for (const fn of this.events) fn(e);
  }
  private log(id: Person, note: Omit<Note, "id" | "at">) {
    this.patch(id, { notes: [...this.worker(id).notes, this.note(note)].slice(-MAX_NOTES) });
  }
  private patch(id: Person, change: Partial<Worker>) {
    this.set({ ...this.state, workers: this.state.workers.map((w) => (w.id === id ? { ...w, ...change } : w)) });
  }
  private set(state: OfficeState) {
    this.state = state;
    for (const fn of this.changed) fn();
  }
}
