"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";
import { AgentBot } from "@/components/app/agent-bot";
import type { Person } from "@/lib/faces";
import type { OfficeState } from "@/lib/office/types";
import { ghostButton, mainButton } from "./styles";

/** Under the office: what waits for the person, and what was finished today. */
export function OfficeLists({ state, onPick }: { state: OfficeState; onPick: (id: Person) => void }) {
  const needs = useTranslations("office.needs");
  const done = useTranslations("office.done");
  const panel = useTranslations("office.panel");
  const who = (id: Person) => state.workers.find((w) => w.id === id) ?? state.workers[0];
  const card = "rounded-3xl glass-card p-6";
  const row = "flex items-center gap-3 py-3";
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <section aria-labelledby="office-needs" className={card}>
        <h2 id="office-needs" className="text-xl font-medium text-navy">
          {needs("title")}
        </h2>
        <ul className="mt-2 divide-y divide-border">
          {state.asks.map((a) => (
            <li key={a.id} className={row}>
              <AgentBot face={who(a.by).face} className="size-9" />
              <p className="min-w-0 flex-1 text-text">
                <span className="line-clamp-3 break-words">{a.text}</span>
                <span className="block truncate text-sm text-text-muted">{needs("from", { name: who(a.by).name, title: a.title })}</span>
              </p>
              <button type="button" onClick={() => onPick(a.by)} className={mainButton}>
                {needs(a.kind === "approval" ? "decide" : "answer")}
              </button>
            </li>
          ))}
          {state.asks.length === 0 ? (
            <li className="py-3 text-text">
              {needs("empty")}
              <span className="block text-sm text-text-muted">{needs("emptyHint")}</span>
            </li>
          ) : null}
        </ul>
      </section>
      <section aria-labelledby="office-done" className={card}>
        <h2 id="office-done" className="text-xl font-medium text-navy">
          {done("title")}
        </h2>
        <ul className="mt-2 divide-y divide-border">
          {state.finished.map((f) => (
            <li key={f.id} className={row}>
              <AgentBot face={who(f.by).face} className="size-9" />
              <p className="min-w-0 flex-1 text-text">
                <span className="line-clamp-2 break-words">{f.title}</span>
                <span className="block text-sm text-text-muted">
                  {f.failed ? done("stopped") : f.simulated ? panel("simulated") : done("by", { name: who(f.by).name, title: who(f.by).title })}
                </span>
              </p>
              {f.href ? (
                <Link href={f.href} className={ghostButton}>
                  {done("open")}
                </Link>
              ) : null}
            </li>
          ))}
          {state.finished.length === 0 ? (
            <li className="py-3 text-text">
              {done("empty")}
              <span className="block text-sm text-text-muted">{done("emptyHint")}</span>
            </li>
          ) : null}
        </ul>
      </section>
    </div>
  );
}
