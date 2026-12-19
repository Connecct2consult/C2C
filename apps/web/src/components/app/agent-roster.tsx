import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { AgentBot } from "@/components/app/agent-bot";
import { formatDateTime } from "@/lib/format";
import type { RosterEntry, RosterState } from "@/lib/roster";

/** "Working for you right now": one card per AI employee with its bot, what it is doing in its own
 *  words, and a link to the task. Built from real tasks only (see lib/roster.ts). */

const CHIP: Record<RosterState, string> = {
  working: "bg-navy text-bg",
  waiting: "bg-accent/10 text-accent",
  next: "bg-surface-muted text-navy",
  done: "bg-success/10 text-success",
  idle: "bg-surface-muted text-text-muted",
};

export async function AgentRoster({ entries, orgId }: { entries: readonly RosterEntry[]; orgId: string }) {
  const t = await getTranslations("dashboard.roster");
  const base = `/app/orgs/${orgId}/command`;
  return (
    <ul className="grid gap-3 sm:grid-cols-2">
      {entries.map((e, i) => {
        const name = e.agent.name;
        const task = e.task?.title ?? "";
        const said =
          e.state === "idle" ? t("say.idle", { name }) : t(`say.${e.state}`, { name, task });
        const card =
          e.state === "working"
            ? "border border-navy/30 bg-surface shadow-lift"
            : e.state === "waiting"
              ? "border border-accent/50 bg-surface shadow-soft"
              : "glass-card";
        return (
          <li key={e.agent.key} className={`flex flex-col gap-3 rounded-2xl p-4 transition-colors ${card}`}>
            <div className="flex items-start gap-3">
              <AgentBot agentKey={e.agent.key} state={e.state} lead={e.agent.kind === "executive"} />
              <div className="min-w-0 flex-1">
                <p className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1">
                  <span className="text-sm font-medium text-navy">{name}</span>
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
                <p className="mt-0.5 line-clamp-2 text-xs text-text-muted">{e.agent.description}</p>
              </div>
            </div>
            <div
              className="bubble-in relative rounded-xl rounded-tl-sm bg-surface-muted/80 px-3 py-2 text-sm text-text"
              style={{ "--d": `${i * 60}ms` } as React.CSSProperties}
            >
              <p className="break-words">{said}</p>
            </div>
            {e.task ? (
              <p className="mt-auto flex flex-wrap items-center justify-between gap-2 text-xs text-text-muted">
                <span>{formatDateTime(e.task.at)}</span>
                <Link href={`${base}/${e.task.id}`} className="font-medium text-navy hover:underline">
                  {e.state === "waiting" ? t("answer") : t("open")}
                </Link>
              </p>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}
