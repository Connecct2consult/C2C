"use client";

import { useTranslations } from "next-intl";
import { type KeyboardEvent, type RefObject, useId, useState } from "react";
import { AgentBot } from "@/components/app/agent-bot";
import type { Worker } from "@/lib/office/types";
import { Problem, useReply } from "./office-panel";
import { mainButton } from "./styles";

const MENTION = /(^|\s)@([^\s@]*)$/;

/** "Tell Adam what you need, or type @ to choose someone". */
export function AskBox({
  workers,
  lead,
  short,
  text,
  setText,
  input,
  onSend,
}: {
  workers: readonly Worker[];
  lead: string;
  short: boolean;
  text: string;
  setText: (text: string) => void;
  input: RefObject<HTMLInputElement | null>;
  /** Returns a problem to show, or nothing. */
  onSend: (text: string) => Promise<string | undefined>;
}) {
  const t = useTranslations("office.ask");
  const id = useId();
  const panel = useTranslations("office.panel");
  const { busy, problem, run } = useReply();
  const [at, setAt] = useState(0);
  const typed = MENTION.exec(text)?.[2]?.toLowerCase();
  const found = typed === undefined ? [] : workers.filter((w) => !w.soon && w.name.toLowerCase().startsWith(typed) && w.name.toLowerCase() !== typed);
  const current = Math.min(at, found.length - 1);

  function choose(w: Worker) {
    setText(text.replace(MENTION, `$1@${w.name} `));
    setAt(0);
  }
  function onKeyDown(e: KeyboardEvent) {
    if (found.length === 0) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      setAt((current + (e.key === "ArrowDown" ? 1 : found.length - 1)) % found.length);
    } else if (e.key === "Enter" || e.key === "Tab") {
      e.preventDefault();
      choose(found[current]);
    } else if (e.key === "Escape") setText(text.replace(MENTION, "$1"));
  }

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (!text.trim() || busy) return;
        void run(async () => {
          const wrong = await onSend(text.trim());
          if (!wrong) setText("");
          return wrong;
        });
      }}
      className="pointer-events-auto relative mx-auto flex w-full max-w-[600px] gap-1.5 rounded-full border border-border-strong bg-surface p-1.5 shadow-lift focus-within:border-navy"
    >
      {found.length > 0 ? (
        <ul id={id} role="listbox" aria-label={t("choose")} className="absolute bottom-full left-4 mb-2 w-64 rounded-2xl border border-border bg-surface p-1.5 shadow-lift">
          {found.map((w, i) => (
            <li
              key={w.id}
              id={`${id}-${w.id}`}
              role="option"
              aria-selected={i === current}
              // Before the box loses focus.
              onPointerDown={(e) => {
                e.preventDefault();
                choose(w);
              }}
              className={`flex cursor-pointer items-center gap-2.5 rounded-xl px-2 py-1.5 ${i === current ? "bg-surface-muted" : "hover:bg-surface-muted"}`}
            >
              <AgentBot face={w.face} className="size-8" />
              <span className="min-w-0 text-sm">
                <span className="block font-medium text-navy">{w.name}</span>
                <span className="block truncate text-xs text-text-muted">{w.title}</span>
              </span>
            </li>
          ))}
        </ul>
      ) : null}
      {problem ? (
        <div className="absolute bottom-full left-4 mb-2 max-w-[calc(100%-2rem)] rounded-2xl border border-border bg-surface px-3 py-2 shadow-lift">
          <Problem text={problem} />
        </div>
      ) : null}
      <input
        ref={input}
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setAt(0);
        }}
        onKeyDown={onKeyDown}
        role="combobox"
        aria-expanded={found.length > 0}
        aria-controls={id}
        aria-autocomplete="list"
        aria-activedescendant={found[current] ? `${id}-${found[current].id}` : undefined}
        aria-label={t("label", { name: lead })}
        placeholder={t(short ? "placeholderShort" : "placeholder", { name: lead })}
        maxLength={4000}
        autoComplete="off"
        className="min-w-0 flex-1 bg-transparent px-4 text-base text-ellipsis text-text outline-none! placeholder:text-text-muted"
      />
      <button type="submit" disabled={busy} className={mainButton}>
        {busy ? panel("sending") : t("send")}
      </button>
    </form>
  );
}
