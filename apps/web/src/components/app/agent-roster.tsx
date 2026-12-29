import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { AgentDesk } from "@/components/app/agent-bot";
import { formatDateTime } from "@/lib/format";
import type { RosterEntry, RosterState } from "@/lib/roster";
import { shorten } from "@/lib/summary";

/** "My team": one card per AI employee with its face, name and job, what it is doing or what it
 *  found, and what it finished lately. Built from real tasks only (see lib/roster.ts). */

const SAID_MAX = 150;

const CHIP: Record<RosterState, string> = {
  working: "bg-navy text-bg",
  waiting: "bg-accent/10 text-accent",
  next: "bg-surface-muted text-navy",
  done: "bg-success/10 text-success",
  idle: "bg-surface-muted text-text-muted",
  soon: "border border-border-strong text-text-muted",
};

export async function AgentRoster({
  entries,
  orgId,
  canAsk,
  canRename = false,
}: {
  entries: readonly RosterEntry[];
  orgId: string;
  canAsk: boolean;
  /** Shows "Change name" (the My team page, for owners and admins). */
  canRename?: boolean;
}) {
  const t = await getTranslations("dashboard.roster");
  const base = `/app/orgs/${orgId}/command`;
  return (
    <ul className="grid gap-3 sm:grid-cols-2">
      {entries.map((e, i) => {
        const name = e.agent.name;
        const said =
          e.colleague && (e.state === "working" || e.state === "next" || e.state === "done")
            ? t(`colleague.${e.state}`)
            : e.task?.outcome
              ? shorten(e.task.outcome, SAID_MAX)
              : t(`say.${e.state}`, { name, title: e.agent.title, task: shorten(e.task?.title ?? "", SAID_MAX) });
        const card =
          e.state === "working"
            ? "border border-navy/30 bg-surface shadow-lift"
            : e.state === "waiting"
              ? "border border-accent/50 bg-surface shadow-soft"
              : "glass-card";
        return (
          <li key={e.agent.key} className={`flex flex-col gap-3 rounded-2xl p-4 transition-colors ${card}`}>
            <div className="flex items-start gap-3">
              <AgentDesk face={e.agent.face} state={e.state} className="w-20 sm:w-24" />
              <div className="min-w-0 flex-1">
                <p className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1">
                  {e.state === "soon" ? (
                    <span className="text-sm font-medium text-navy">{name}</span>
                  ) : (
                    <Link href={`/app/orgs/${orgId}/team/${e.agent.key}`} className="text-sm font-medium text-navy hover:underline">
                      {name}
                    </Link>
                  )}
                  <span className={`inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-medium ${CHIP[e.state]}`}>
                    {e.state === "working" ? (
                      <span aria-hidden className="inline-flex gap-0.5">
                        <span className="typing-dot size-1 rounded-full bg-current" />
                        <span className="typing-dot size-1 rounded-full bg-current" />
                        <span className="typing-dot size-1 rounded-full bg-current" />
                      </span>
                    ) : null}
                    {t(`state.${e.state}`)}
                  </span>
                </p>
                <p className="text-xs font-medium text-text-muted">{e.agent.title}</p>
                <p className="mt-1 line-clamp-2 text-xs text-text-muted">{e.agent.description}</p>
              </div>
            </div>
            <div
              className="bubble-in relative rounded-xl rounded-tl-sm bg-surface-muted/80 px-3 py-2 text-sm text-text"
              style={{ "--d": `${i * 60}ms` } as React.CSSProperties}
            >
              <p className="break-words">{said}</p>
            </div>
            {e.task ? (
              <p className="flex flex-wrap items-center justify-between gap-2 text-xs text-text-muted">
                <span>{formatDateTime(e.task.at)}</span>
                <Link href={`${base}/${e.task.id}`} className="font-medium text-navy hover:underline">
                  {e.state === "waiting" ? t("answer") : t("open")}
                </Link>
              </p>
            ) : null}
            {e.state === "soon" ? null : (
              <div className="mt-auto flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3 text-xs text-text-muted">
                <span>{t("finished", { count: e.agent.finished_this_week })}</span>
                <span className="flex items-center gap-3">
                  {canRename ? (
                    <Link
                      href={`/app/orgs/${orgId}/team/${e.agent.key}`}
                      aria-label={t("customiseWho", { name })}
                      className="py-1.5 font-medium text-navy hover:underline"
                    >
                      {t("customise")}
                    </Link>
                  ) : null}
                  {canAsk ? (
                    <Link
                      href={base}
                      aria-label={t("giveWorkTo", { name })}
                      className="rounded-full bg-navy px-3 py-1.5 font-medium text-bg transition-colors hover:bg-navy/90"
                    >
                      {t("giveWork")}
                    </Link>
                  ) : null}
                </span>
              </div>
            )}
          </li>
        );
      })}
    </ul>
  );
}
