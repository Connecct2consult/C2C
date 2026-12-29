"use client";

import { useFormatter, useTranslations } from "next-intl";
import { type PointerEvent, type ReactNode, useEffect, useEffectEvent, useRef, useState, useSyncExternalStore } from "react";
import { AgentBot } from "@/components/app/agent-bot";
import { Icon } from "@/components/site/icons";
import { type Person, faceLook } from "@/lib/faces";
import type { Finished, OfficeSource, Worker } from "@/lib/office/types";
import { AskBox } from "./ask-box";
import { OfficeLists } from "./office-lists";
import { OfficePanel } from "./office-panel";
import type { Look } from "./scene/kit";
import type { OfficeScene } from "./scene/scene";
import { FRAME, LIST_FRAME } from "./styles";

/** The office itself: the 3D room, the names, the message bubble and the side panel. It shows what
 *  its source says (real work on the dashboard, the example on the website). The 3D part loads after
 *  the page, and a device that cannot draw it, or a very small screen, gets a simple list. */

const NARROW = 820;
const HEADER = 64;
const TINY = 340;
const BUBBLE_LENGTH = 160;

function useMedia(query: string) {
  return useSyncExternalStore(
    (fn) => {
      const m = window.matchMedia(query);
      m.addEventListener("change", fn);
      return () => m.removeEventListener("change", fn);
    },
    () => window.matchMedia(query).matches,
    () => false,
  );
}

export type OfficeStageProps = {
  source: OfficeSource;
  /** Over the office, at the top left. */
  title?: ReactNode;
  /** The made-up example: marked as such, and it takes no messages. */
  example?: boolean;
  /** The person may give work. */
  canAsk?: boolean;
  /** Offered when nobody is working. */
  suggestions?: readonly string[];
  frame?: string;
  children?: ReactNode;
};

export function OfficeStage({ source, title, example = false, canAsk = false, suggestions = [], frame = FRAME, children }: OfficeStageProps) {
  const t = useTranslations("office");
  const format = useFormatter();
  const state = useSyncExternalStore(source.subscribe, source.getState);
  const [hot, setHot] = useState<Person | null>(null);
  const [open, setOpen] = useState<Person | null>(null);
  /** Kept while the panel slides away. */
  const [lastOpen, setLastOpen] = useState<Person>("adam");
  const [draft, setDraft] = useState("");
  const [narrow, setNarrow] = useState<boolean | null>(null);
  const [drawing, setDrawing] = useState<"loading" | "on" | "failed">("loading");
  const still = useMedia("(prefers-reduced-motion: reduce)");
  const tiny = useMedia(`(max-width: ${TINY}px)`);
  const box = useRef<HTMLDivElement>(null);
  const top = useRef<HTMLElement>(null);
  const bubble = useRef<HTMLDivElement>(null);
  const askInput = useRef<HTMLInputElement>(null);
  const tags = useRef(new Map<Person, HTMLButtonElement>());
  const scene = useRef<OfficeScene | null>(null);
  const tapped = useRef(false);
  const flat = tiny || drawing === "failed";
  // Plain words, so that new translations objects (each page refresh) do not build the office again.
  const planWord = t("screen.plan");
  const waitingWord = t("screen.waiting");
  const faces = state.workers.map((w) => w.face).join();

  function pick(id: Person | null) {
    setOpen(id);
    if (id) {
      setLastOpen(id);
      // The panel fills the office: all of it should be on the screen, its message box too.
      const at = top.current?.getBoundingClientRect();
      if (at && (at.top < HEADER || at.bottom > window.innerHeight)) top.current?.scrollIntoView({ block: "start", behavior: still ? "auto" : "smooth" });
    }
    else if (open) tags.current.get(open)?.focus({ preventScroll: true });
    setHot(null);
  }
  const pickFromScene = useEffectEvent(pick);
  const current = useEffectEvent(() => ({ hot, open }));

  useEffect(() => source.start(), [source]);

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const watch = new ResizeObserver(() => el.clientWidth && setNarrow(el.clientWidth <= NARROW));
    watch.observe(el);
    return () => watch.disconnect();
  }, []);

  // The 3D part: its own file, asked for once the page is settled.
  useEffect(() => {
    if (narrow === null || tiny || !box.current) return;
    const holder = box.current;
    let made: OfficeScene | null = null;
    let gone = false;
    const undo: (() => void)[] = [];
    const looks = new Map<Person, Look>();
    const look = (id: Person): Look => {
      let l = looks.get(id);
      if (!l) {
        const css = getComputedStyle(tags.current.get(id) ?? document.body);
        const v = (k: string) => css.getPropertyValue(k).trim() || "#1f3d73";
        l = { main: v("--bot"), deep: v("--bot-deep"), glow: v("--bot-glow"), line: v("--bot-line"), shell: v("--bot-shell"), screen: v("--bot-screen") };
        looks.set(id, l);
      }
      return l;
    };
    async function start() {
      try {
        const { createOffice } = await import("./scene/scene");
        if (gone) return;
        made = createOffice({
          box: holder,
          narrow: narrow!,
          still,
          state: source.getState,
          look,
          dark: () => document.documentElement.classList.contains("dark"),
          font: getComputedStyle(document.body).fontFamily,
          words: { plan: planWord, waiting: waitingWord },
          tag: (id) => tags.current.get(id) ?? null,
          bubble: () => bubble.current,
          onHover: setHot,
          onPick: pickFromScene,
          onLost: () => setDrawing("failed"),
        });
      } catch {
        if (!gone) setDrawing("failed");
        return;
      }
      const office = made;
      const now = current();
      office.hover(now.hot);
      office.focus(now.open);
      scene.current = office;
      undo.push(
        source.onEvent((e) => {
          if (e.type === "handOver") office.handOver(e.from, e.to);
          else if (e.type === "finished") office.celebrate(e.by);
        }),
      );
      undo.push(source.subscribe(office.refresh));
      const theme = new MutationObserver(() => {
        looks.clear();
        office.repaint();
      });
      theme.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
      undo.push(() => theme.disconnect());
      setDrawing("on");
    }
    const idle = window.requestIdleCallback ? window.requestIdleCallback(() => void start(), { timeout: 1200 }) : window.setTimeout(() => void start(), 200);
    return () => {
      gone = true;
      if (window.cancelIdleCallback) window.cancelIdleCallback(idle);
      else window.clearTimeout(idle);
      for (const fn of undo) fn();
      scene.current = null;
      made?.dispose();
    };
  }, [narrow, still, tiny, source, faces, planWord, waitingWord]);

  useEffect(() => scene.current?.hover(hot), [hot]);
  useEffect(() => scene.current?.focus(open), [open]);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && pickFromScene(null);
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  const by = (id: Person) => state.workers.find((w) => w.id === id) ?? state.workers[0];
  const lead = by("adam");
  const status = (w: Worker) => t(`status.${w.soon ? "soon" : w.coming ? "coming" : w.status}`, { name: w.waitsFor ? by(w.waitsFor).name : "" });
  const sentence = (w: Worker) => {
    const key = w.soon ? "soon" : w.coming ? "coming" : w.colleague && w.status === "plan" ? "planColleague" : w.status;
    const text = t(`bubble.${key}`, {
      name: w.name,
      doing: w.job?.doing ?? "",
      question: state.asks.find((a) => a.by === w.id)?.text ?? "",
      title: w.job?.title ?? "",
      other: w.waitsFor ? by(w.waitsFor).name : "",
      lead: lead.name,
    });
    return text.length > BUBBLE_LENGTH ? `${text.slice(0, BUBBLE_LENGTH)}…` : text;
  };

  async function send(text: string, to?: Person, about?: Finished | null) {
    const sent = await source.send?.(text, to, about);
    if (sent?.to && sent.to !== open) pick(sent.to);
    return sent?.error;
  }

  const busy = state.workers.filter((w) => w.status === "work");
  const asking = state.asks[0] && by(state.asks[0].by);
  const calm = busy.length === 0 && lead.status !== "plan" && state.workers.every((w) => !w.coming && w.status !== "wait");
  const summary = [
    busy.length
      ? t("summary.working", { names: format.list(busy.map((w) => w.name)), count: busy.length })
      : calm
        ? t("summary.ready")
        : t("summary.leading", { name: lead.name }),
    asking ? t("summary.asks", { name: asking.name }) : t("summary.calm"),
  ].join(" ");
  const round = "inline-grid size-11 place-items-center rounded-full border border-border bg-surface text-navy hover:bg-surface-muted";
  const overlay = !flat && narrow === false;
  const starters =
    canAsk && calm && suggestions.length > 0 ? (
      <div className={overlay ? `absolute top-4 right-8 z-10 flex flex-col items-end gap-1.5 transition-opacity duration-300 ${open ? "invisible opacity-0" : ""}` : "flex flex-wrap items-center gap-2 px-1"}>
        <span className="text-sm text-text-muted">{t("ask.start")}</span>
        {suggestions.map((s) => (
          <button
            key={s}
            type="button"
            onClick={() => {
              setDraft(s);
              askInput.current?.focus();
            }}
            className="min-h-11 rounded-full border border-border bg-surface px-4 text-start md:min-h-10 text-sm text-navy shadow-soft transition-colors hover:border-border-strong hover:bg-surface-muted"
          >
            {s}
          </button>
        ))}
      </div>
    ) : null;

  return (
    <div className="relative flex flex-col gap-6">
      <section ref={top} aria-label={t("label")} className={`scroll-mt-20 ${flat ? LIST_FRAME : frame}`} data-drawing={flat ? "list" : drawing}>
        <div ref={box} className={`absolute inset-0 ${flat ? "pointer-events-none" : ""}`} />
        <div className={`pointer-events-none max-w-[min(360px,calc(100%-2rem))] transition-opacity duration-300 ${flat ? "p-5" : `absolute top-4 left-5 sm:top-6 sm:left-8 ${open ? "opacity-0" : ""}`}`}>
          {title}
          {example ? <p className="mt-1.5 inline-block rounded-full bg-accent-soft px-2.5 py-0.5 text-xs font-medium text-navy">{t("exampleNote")}</p> : null}
          {/* On a phone it would cover Maya; "Needs you" says the same below. */}
          {example ? null : <p className={`mt-1.5 text-sm text-text-muted ${flat ? "" : "max-md:hidden"}`}>{summary}</p>}
          {state.stale ? (
            <p role="status" className="mt-1.5 text-sm text-text-muted">
              {t("stale")}
            </p>
          ) : null}
          {drawing === "loading" && !flat ? (
            <p role="status" className="mt-3 text-sm text-text-muted">
              {t("loading")}
            </p>
          ) : null}
          {drawing === "failed" ? (
            <p role="status" className="mt-3 text-text">
              <span className="block font-medium text-navy">{t("no3dTitle")}</span>
              {t("no3dText")}
            </p>
          ) : null}
        </div>

        {/* The names: buttons that follow the desks, and the simple list when there is no 3D. */}
        <ul className={flat ? "flex flex-col gap-2 p-4 pt-0" : "pointer-events-none absolute inset-0 isolate"}>
          {state.workers.map((w) => (
            <li key={w.id}>
              <button
                type="button"
                ref={(el) => {
                  if (el) tags.current.set(w.id, el);
                  else tags.current.delete(w.id);
                }}
                aria-label={`${w.name}, ${w.title}. ${status(w)}. ${sentence(w)}`}
                onPointerEnter={(e: PointerEvent) => e.pointerType === "mouse" && setHot(w.id)}
                onPointerLeave={(e: PointerEvent) => e.pointerType === "mouse" && setHot(null)}
                // On a phone the first tap shows the message bubble, the second opens the panel.
                onPointerDown={(e: PointerEvent) => {
                  tapped.current = e.pointerType !== "mouse" && hot !== w.id && !flat;
                }}
                onFocus={() => setHot(w.id)}
                onBlur={() => setHot(null)}
                onClick={() => {
                  if (tapped.current) setHot(w.id);
                  else pick(w.id);
                  tapped.current = false;
                }}
                className={`bot-${faceLook(w.face).who} pointer-events-auto items-center gap-2 border bg-surface text-sm shadow-soft ${w.status === "ask" ? "border-coral" : "border-border"} ${
                  flat
                    ? "flex w-full rounded-2xl p-3 text-start"
                    : `absolute top-0 left-0 inline-flex rounded-full py-1.5 pr-3 pl-2.5 whitespace-nowrap transition-opacity duration-200 will-change-transform ${drawing === "on" ? "" : "opacity-0"} ${hot === w.id ? "z-10" : hot && hot !== "adam" && w.id !== "adam" ? "opacity-35" : ""}`
                }`}
              >
                {flat ? (
                  <AgentBot face={w.face} className="size-10" />
                ) : (
                  <span aria-hidden className={`size-2.5 rounded-full bg-(--bot) ${w.status === "work" || w.status === "plan" ? "office-now" : ""}`} />
                )}
                <span className={flat ? "min-w-0" : "contents"}>
                  <span className="max-w-40 truncate font-medium text-navy">{w.name}</span>
                  <span className={`text-text-muted ${flat ? "block" : "text-[0.8125rem] max-md:hidden"}`}>{flat ? sentence(w) : status(w)}</span>
                </span>
              </button>
            </li>
          ))}
        </ul>
        {flat ? null : (
          <div
            ref={bubble}
            aria-hidden
            className={`pointer-events-none absolute top-0 left-0 max-w-64 rounded-2xl rounded-bl-md bg-navy px-3.5 py-2 text-sm text-bg shadow-lift transition-opacity duration-150 ${hot && !open ? "" : "opacity-0"}`}
          >
            {hot ? sentence(by(hot)) : null}
          </div>
        )}

        {flat ? null : (
          // Clear of the message box: a column beside it, or at the top right where the office is narrow.
          <div className={`absolute flex gap-1.5 ${canAsk ? "flex-col" : ""} ${canAsk && narrow ? "top-4 right-4" : "bottom-5 left-5 sm:left-8"}`}>
            <button type="button" aria-label={t("view.in")} className={round} onClick={() => scene.current?.zoom(0.8)}>
              <Icon name="plus" className="size-4" />
            </button>
            <button type="button" aria-label={t("view.out")} className={round} onClick={() => scene.current?.zoom(1.25)}>
              <span aria-hidden className="h-0.5 w-3.5 rounded-full bg-current" />
            </button>
            <button
              type="button"
              aria-label={t("view.home")}
              className={round}
              onClick={() => {
                setOpen(null);
                scene.current?.home();
              }}
            >
              <svg aria-hidden viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round">
                <path d="M4 11.500 12 4.500l8 7V20h-5.500v-5h-5v5H4z" />
              </svg>
            </button>
          </div>
        )}
        {overlay ? starters : null}

        <OfficePanel
          worker={by(lastOpen)}
          state={state}
          open={open !== null}
          status={status(by(lastOpen))}
          canAsk={canAsk}
          example={example}
          onClose={() => pick(null)}
          onSend={(text, about) => send(text, lastOpen, about)}
          onAnswer={async (ask, answer) => source.answer?.(ask, answer)}
          onPick={pick}
        />
      </section>
      {overlay ? null : starters}

      {example ? null : <OfficeLists state={state} onPick={pick} />}
      {children}

      {/* Always in reach: stays at the bottom of the window on the whole page. */}
      {canAsk ? (
        <div className={`pointer-events-none sticky bottom-4 z-20 px-3 transition-[opacity,visibility] duration-300 ${open ? "invisible opacity-0" : ""}`}>
          <AskBox workers={state.workers} lead={lead.name} short={narrow === true} text={draft} setText={setDraft} input={askInput} onSend={(text) => send(text)} />
        </div>
      ) : null}
    </div>
  );
}
