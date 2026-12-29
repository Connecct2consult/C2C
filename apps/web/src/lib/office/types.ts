import type { Person } from "@/lib/faces";

/** What the live office shows. The office only reads this, so it does not know whether the work is
 *  real (live.ts) or the made-up example on the website (story.ts). */

export type OfficeStatus = "plan" | "rest" | "work" | "ask" | "done" | "wait";
export type NoteValues = Record<string, string | number>;
/** One line in the side panel: ready words, or a sentence of ours (messages: office.notes). */
export type Note = { id: number | string; at: number; mine?: boolean; text?: string; key?: string; values?: NoteValues };
export type Finished = {
  id: number | string;
  by: Person;
  title: string;
  at: number;
  /** The example shows its answer in the panel; real work opens its own page. */
  result?: string;
  href?: string;
  /** It stopped before it was done. */
  failed?: boolean;
  /** No AI model was called (a copy of C2C without an AI key). */
  simulated?: boolean;
};
/** Something only the person can settle. */
export type Ask = {
  id: string;
  by: Person;
  kind: "question" | "approval";
  text: string;
  title: string;
  href?: string;
};
export type Worker = {
  /** The desk. A company can give the employee another name and face. */
  id: Person;
  face: string;
  name: string;
  title: string;
  status: OfficeStatus;
  /** Work is on its way to the desk. */
  coming: boolean;
  /** Not part of the team yet. */
  soon?: boolean;
  /** Busy with a request of a colleague, about which nothing else is known. */
  colleague?: boolean;
  job: { title: string; doing: string } | null;
  progress: number;
  notes: readonly Note[];
  queue: readonly { title: string }[];
  /** The last finished work, until the next one starts. */
  finished: Finished | null;
  waitsFor: Person | null;
};
export type OfficeState = {
  workers: readonly Worker[];
  finished: readonly Finished[];
  asks: readonly Ask[];
  /** Who hands work straight to whom: [first, then]. */
  links: readonly (readonly [Person, Person])[];
  /** The latest state could not be read: this is the last one that could. */
  stale?: boolean;
};
export type OfficeEvent =
  | { type: "handOver"; from: Person; to: Person } | { type: "finished"; by: Person }
  /** A request ended, so the rest of the page may have changed. */
  | { type: "settled" };

export type Sent = { to?: Person; error?: string };
export type OfficeSource = {
  getState(): OfficeState;
  subscribe(fn: () => void): () => void;
  onEvent(fn: (e: OfficeEvent) => void): () => void;
  /** Starts the work or follows it; returns how to stop. */
  start(): () => void;
  /** `about`: finished work the message is about. The example on the website takes no messages. */
  send?(text: string, to?: Person, about?: Finished | null): Promise<Sent>;
  /** Returns an error to show, or nothing. */
  answer?(ask: Ask, answer: string | boolean): Promise<string | undefined>;
};

/** Who a message names with @, and the message without that. Longest name first, so "@Mary Ann"
 *  is not taken for "@Mary". */
export function mentioned(text: string, workers: readonly Worker[]): { to?: Worker; rest: string } {
  const low = text.toLocaleLowerCase();
  for (const w of [...workers].sort((a, b) => b.name.length - a.name.length)) {
    const tag = `@${w.name.toLocaleLowerCase()}`;
    for (let at = low.indexOf(tag); at >= 0; at = low.indexOf(tag, at + 1)) {
      const before = low[at - 1] ?? " ";
      const after = low[at + tag.length] ?? " ";
      if (/\s/.test(before) && !/[\p{L}\p{M}\p{N}]/u.test(after)) {
        return { to: w, rest: `${text.slice(0, at)} ${text.slice(at + tag.length)}`.replace(/\s+/g, " ").replace(/^[\s,:]+|\s+$/g, "") };
      }
    }
  }
  return { rest: text.trim() };
}
