"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";
import { type FormEvent, useEffect, useId, useRef, useState } from "react";
import { AgentBot } from "@/components/app/agent-bot";
import { Icon } from "@/components/site/icons";
import { type Person, faceLook } from "@/lib/faces";
import type { Ask, Finished, Note, OfficeState, Worker } from "@/lib/office/types";
import { ghostButton, mainButton } from "./styles";

const clock = (at: number) => new Date(at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
/** Returns a problem to show, or nothing. */
type Reply = Promise<string | undefined>;

/** The side panel: what one employee is doing, step by step, and a box to write to it. */
export function OfficePanel({
  worker,
  state,
  open,
  status,
  canAsk,
  example,
  onClose,
  onSend,
  onAnswer,
  onPick,
}: {
  worker: Worker;
  state: OfficeState;
  open: boolean;
  status: string;
  canAsk: boolean;
  example: boolean;
  onClose: () => void;
  onSend: (text: string, about: Finished | null) => Reply;
  onAnswer: (ask: Ask, answer: string | boolean) => Reply;
  onPick: (id: Person) => void;
}) {
  const t = useTranslations("office.panel");
  const notes = useTranslations("office.notes");
  const list = useRef<HTMLDivElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const lead = worker.id === "adam";
  const lastNote = worker.notes.at(-1)?.id;
  const asks = example ? [] : state.asks.filter((a) => a.by === worker.id);

  useEffect(() => {
    if (open) heading.current?.focus({ preventScroll: true });
  }, [open, worker.id]);
  useEffect(() => {
    const el = list.current;
    if (el) el.scrollTop = lead ? 0 : el.scrollHeight;
  }, [lead, lastNote, worker.id, worker.status]);

  const words = (n: Note) => n.text ?? (n.key ? notes(n.key, n.values) : "");
  const active = worker.status === "work" || worker.status === "ask" || worker.status === "plan";

  return (
    <aside
      aria-label={t("label")}
      inert={!open}
      className={`bot-${faceLook(worker.face).who} absolute z-20 flex flex-col overflow-hidden rounded-3xl border border-border bg-surface shadow-lift duration-450 ease-out-soft max-md:inset-x-2 max-md:bottom-2 max-md:h-[min(62%,460px)] md:top-4 md:right-4 md:bottom-4 md:w-[360px] ${
        open ? "transition-transform" : "invisible transition-[transform,visibility] max-md:translate-y-[calc(100%+24px)] md:translate-x-[calc(100%+32px)]"
      }`}
    >
      <div className="flex items-center gap-3 border-b border-border py-3 pr-3 pl-4">
        <AgentBot face={worker.face} className="size-13" />
        <div className="min-w-0 flex-1">
          <h2 ref={heading} tabIndex={-1} className="flex items-center gap-2 text-xl font-medium text-navy outline-none!">
            <span className="truncate">{worker.name}</span>
            <span className="rounded-md bg-ink px-1.5 py-0.5 text-xs font-medium text-on-ink">{t("ai")}</span>
          </h2>
          <p className="text-sm text-text-muted">{t("role", { title: worker.title, status })}</p>
        </div>
        <button type="button" onClick={onClose} aria-label={t("close")} className="inline-grid size-11 shrink-0 place-items-center rounded-full bg-surface-muted text-navy hover:bg-border">
          <Icon name="close" className="size-4" />
        </button>
      </div>

      <div ref={list} tabIndex={0} className="flex-1 overflow-y-auto px-4 py-3.5 text-[0.9375rem]">
        {lead && asks.length ? <Asks asks={asks} canAsk={canAsk} onAnswer={onAnswer} className="mb-5" /> : null}
        {lead ? <Plan state={state} onPick={onPick} /> : null}
        {lead || worker.job ? <h3 className="mb-2 font-medium break-words text-navy">{lead ? t("log", { name: worker.name }) : worker.job?.title}</h3> : null}
        <ol role="log">
          {worker.notes.map((n, i) => {
            const now = active && !n.mine && i === worker.notes.length - 1;
            return (
              <li key={n.id} className={`bubble-in grid grid-cols-[14px_1fr_auto] gap-2.5 py-1.5 ${now ? "font-medium text-text" : n.mine ? "text-navy" : "text-text-muted"}`}>
                <span aria-hidden className={`mt-[7px] ml-0.5 size-2 rounded-full ${n.mine ? "bg-coral" : "bg-(--bot)"} ${now ? "office-now" : n.mine ? "" : "opacity-55"}`} />
                <span className="min-w-0 break-words">{words(n)}</span>
                <time dateTime={new Date(n.at).toISOString()} className="pt-0.5 text-xs font-normal text-text-muted tabular-nums">
                  {clock(n.at)}
                </time>
              </li>
            );
          })}
        </ol>
        {worker.notes.length === 0 ? (
          <p className="text-text-muted">{worker.soon ? t("soon", { name: worker.name }) : lead ? t("logEmpty") : t(canAsk ? "resting" : "restingReadOnly", { name: worker.name })}</p>
        ) : null}
        {!lead && asks.length ? <Asks asks={asks} canAsk={canAsk} onAnswer={onAnswer} className="mt-3" /> : null}
        {worker.finished ? <Result key={worker.finished.id} work={worker.finished} /> : null}
      </div>

      {example ? (
        <p className="border-t border-border px-4 py-3 text-sm text-text-muted">{t("example")}</p>
      ) : canAsk && !worker.soon ? (
        <MessageForm key={`${worker.id}-${worker.finished?.id}`} name={worker.name} about={worker.finished} onSend={onSend} />
      ) : null}
    </aside>
  );
}

/** Finished work: real work opens its own page, the example shows its answer here. */
function Result({ work }: { work: Finished }) {
  const t = useTranslations("office.panel");
  const [shown, setShown] = useState(false);
  return (
    <div className="mt-3 rounded-2xl bg-surface-muted p-3">
      <div className="flex items-center gap-3">
        <p className="min-w-0 flex-1 font-medium break-words text-navy">
          {work.title}
          {work.simulated ? <span className="block text-sm font-normal text-text-muted">{t("simulated")}</span> : null}
        </p>
        {work.href ? (
          <Link href={work.href} className={ghostButton}>
            {t("open")}
          </Link>
        ) : (
          <button type="button" aria-expanded={shown} onClick={() => setShown(!shown)} className={ghostButton}>
            {shown ? t("hide") : t("open")}
          </button>
        )}
      </div>
      {shown ? <p className="mt-2 text-text">{work.result}</p> : null}
    </div>
  );
}

/** Questions and approvals, answered right here. */
function Asks({ asks, canAsk, onAnswer, className }: { asks: Ask[]; canAsk: boolean; onAnswer: (ask: Ask, answer: string | boolean) => Reply; className: string }) {
  return (
    <ul className={`flex flex-col gap-3 ${className}`}>
      {asks.map((a) => (
        <li key={a.id} className="rounded-2xl border border-coral bg-surface p-3">
          <AskCard ask={a} canAsk={canAsk} onAnswer={(x) => onAnswer(a, x)} />
        </li>
      ))}
    </ul>
  );
}

function AskCard({ ask, canAsk, onAnswer }: { ask: Ask; canAsk: boolean; onAnswer: (answer: string | boolean) => Reply }) {
  const t = useTranslations("office.panel");
  const id = useId();
  const [text, setText] = useState("");
  const { busy, problem, run } = useReply();
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        void run(() => onAnswer(text.trim()));
      }}
      className="flex flex-col gap-2"
    >
      <p className="text-sm break-words text-text-muted">{ask.title}</p>
      <p className="break-words whitespace-pre-line text-navy">{ask.text}</p>
      {ask.kind === "question" && canAsk ? (
        <>
          <label htmlFor={id} className="sr-only">
            {t("answerLabel")}
          </label>
          <textarea
            id={id}
            value={text}
            onChange={(e) => setText(e.target.value)}
            required
            minLength={2}
            maxLength={2000}
            rows={2}
            placeholder={t("answerPlaceholder")}
            className="w-full resize-none rounded-2xl border border-border-strong bg-bg px-3.5 py-2.5 text-base text-text placeholder:text-text-muted"
          />
        </>
      ) : null}
      <Problem text={problem} />
      <div className="flex flex-wrap items-center gap-2">
        {ask.kind === "approval" ? (
          <>
            <button type="button" disabled={busy} onClick={() => void run(() => onAnswer(true))} className={mainButton}>
              {t("approve")}
            </button>
            <button type="button" disabled={busy} onClick={() => void run(() => onAnswer(false))} className={ghostButton}>
              {t("reject")}
            </button>
          </>
        ) : canAsk ? (
          <button type="submit" disabled={busy} className={mainButton}>
            {busy ? t("sending") : t("answer")}
          </button>
        ) : null}
        {ask.href ? (
          <Link href={ask.href} className="inline-flex min-h-11 items-center px-2 text-sm font-medium text-navy hover:underline">
            {t("details")}
          </Link>
        ) : null}
      </div>
    </form>
  );
}

/** Adam's panel: who has which job, what is done and what is next. */
function Plan({ state, onPick }: { state: OfficeState; onPick: (id: Person) => void }) {
  const t = useTranslations("office.panel");
  return (
    <>
      <h3 className="mb-1 font-medium text-navy">{t("plan")}</h3>
      <ul className="mb-5 divide-y divide-border">
        {state.workers
          .filter((w) => w.id !== "adam")
          .map((w) => {
            const at = w.soon ? "soon" : w.coming ? "coming" : w.status === "plan" ? "work" : w.finished && w.status !== "ask" ? "done" : w.status;
            return (
              <li key={w.id}>
                <button type="button" onClick={() => onPick(w.id)} className="flex w-full items-center gap-2.5 rounded-lg py-2 text-start hover:bg-surface-muted">
                  <AgentBot face={w.face} className="size-8" />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-text">
                      {t("planItem", { name: w.name, title: w.waitsFor ? t("planWaits", { name: state.workers.find((x) => x.id === w.waitsFor)!.name }) : (w.job?.title ?? t("planNone")) })}
                    </span>
                    {w.queue[0] ? <span className="block truncate text-sm text-text-muted">{t("planNext", { title: w.queue[0].title })}</span> : null}
                  </span>
                  <span className={`text-sm ${at === "ask" ? "font-medium text-accent" : at === "done" ? "text-success" : "text-text-muted"}`}>{t(`state.${at}`)}</span>
                </button>
              </li>
            );
          })}
      </ul>
    </>
  );
}

function MessageForm({ name, about, onSend }: { name: string; about: Finished | null; onSend: (text: string, about: Finished | null) => Reply }) {
  const t = useTranslations("office.panel");
  const [text, setText] = useState("");
  const [fresh, setFresh] = useState(false);
  const { busy, problem, run } = useReply();
  const topic = fresh ? null : about;
  function submit(e: FormEvent) {
    e.preventDefault();
    if (!text.trim() || busy) return;
    void run(async () => {
      const wrong = await onSend(text.trim(), topic);
      if (!wrong) setText("");
      return wrong;
    });
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-1.5 border-t border-border p-3">
      <Problem text={problem} />
      {topic ? (
        <p className="flex items-center gap-2 px-1 text-sm text-text-muted">
          <span className="min-w-0 flex-1 truncate">{t("about", { title: topic.title })}</span>
          <button type="button" onClick={() => setFresh(true)} className="min-h-6 shrink-0 font-medium text-navy hover:underline">
            {t("aboutNew")}
          </button>
        </p>
      ) : null}
      <div className="flex gap-1.5">
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          maxLength={4000}
          autoComplete="off"
          aria-label={t("messageLabel", { name })}
          placeholder={t("message", { name })}
          className="min-h-11 min-w-0 flex-1 rounded-full border border-border bg-bg px-4 text-base text-text placeholder:text-text-muted"
        />
        <button type="submit" disabled={busy} className={mainButton}>
          {busy ? t("sending") : t("send")}
        </button>
      </div>
    </form>
  );
}

export function Problem({ text }: { text: string | undefined }) {
  return text ? (
    <p role="alert" className="px-1 text-sm break-words text-danger">
      {text}
    </p>
  ) : null;
}

/** One answer at a time: busy while it is on its way, then the problem if there was one. */
export function useReply() {
  const t = useTranslations("common");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string>();
  async function run(send: () => Reply) {
    setBusy(true);
    setProblem(undefined);
    try {
      setProblem(await send());
    } catch {
      setProblem(t("genericError")); // the connection dropped
    }
    setBusy(false);
  }
  return { busy, problem, run };
}
