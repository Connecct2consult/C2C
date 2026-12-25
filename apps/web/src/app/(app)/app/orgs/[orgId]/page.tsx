import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { AgentRoster } from "@/components/app/agent-roster";
import { agentIcon } from "@/components/app/agent-bot";
import { LiveRefresh } from "@/components/app/live-refresh";
import { LoadingText } from "@/components/loading";
import { Icon, type IconName } from "@/components/site/icons";
import { ApiError, apiRead } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { DASHBOARD_CARDS, type BusinessDashboard, cardCount, dueHref, dueState } from "@/lib/dashboard";
import { formatCredits, formatDate, formatDateTime, formatNumber } from "@/lib/format";
import { uiPermissions } from "@/lib/navigation";
import { buildRoster, handledBy, rosterCounts, rosterIsLive, weekActivity } from "@/lib/roster";
import { type Agent, type Task, type TaskSummary, statusKey, statusTone } from "@/lib/tasks";
import type { Me } from "@/lib/types";

type Props = PageProps<"/app/orgs/[orgId]">;

export async function generateMetadata() {
  return { title: (await getTranslations("dashboard"))("title") };
}

const LATER = ["knowledge", "billing", "finance"] as const;
/** The approvals list returns at most this many (approvals router limit). */
const APPROVAL_LIMIT = 200;
const CARD_ICONS: Record<string, IconName> = {
  activeClients: "handshake",
  openProjects: "briefcase",
  openRequests: "message",
  openDeliverables: "check",
};
/** The API returns at most this many tasks in its list (tasks router LIST_LIMIT). */
const TASK_LIST_LIMIT = 50;
/** How many of the newest tasks the roster and the activity table read in full (one request each). */
const ROSTER_TASKS = 8;

const primary =
  "inline-flex items-center justify-center gap-1.5 rounded-full bg-navy px-5 py-2.5 text-sm font-medium text-bg shadow-soft transition-colors hover:bg-navy/90 active:scale-[0.98]";
const secondary =
  "inline-flex items-center justify-center gap-1.5 rounded-full glass-card px-5 py-2.5 text-sm font-medium text-navy transition-colors hover:bg-surface active:scale-[0.98]";
const panel = "rounded-3xl glass-card p-6";
const weekday = new Intl.DateTimeFormat("en-GB", { weekday: "short", timeZone: "UTC" });

async function loadTeam(orgId: string) {
  const [agents, tasks] = await Promise.all([
    apiRead<Agent[]>(`/v1/orgs/${orgId}/agents`),
    apiRead<TaskSummary[]>(`/v1/orgs/${orgId}/tasks`),
  ]);
  const details = await Promise.all(
    tasks.slice(0, ROSTER_TASKS).map((x) => apiRead<Task>(`/v1/orgs/${orgId}/tasks/${x.id}`)),
  );
  return { agents, tasks, details };
}

async function Dashboard({ params }: Pick<Props, "params">) {
  const { orgId } = await params;
  if (!isUuid(orgId)) notFound();
  const me = await apiRead<Me>("/v1/me");
  const membership = me.memberships.find((m) => m.org_id === orgId);
  if (!membership) notFound();
  const perms = uiPermissions(membership.role);

  let data: BusinessDashboard | null = null;
  let members: { status: string }[] | null = null;
  let team: { agents: Agent[]; tasks: TaskSummary[]; details: Task[] } | null = null;
  let pending: { id: string }[] | null = null;
  let wallet: { available: number } | null = null;
  try {
    [data, members, team, pending, wallet] = await Promise.all([
      perms.has("business.read") ? apiRead<BusinessDashboard>(`/v1/orgs/${orgId}/business/dashboard`) : null,
      perms.has("members.read") ? apiRead<{ status: string }[]>(`/v1/orgs/${orgId}/members`) : null,
      perms.has("tasks.read") ? loadTeam(orgId) : null,
      perms.has("approvals.decide")
        ? apiRead<{ id: string }[]>(`/v1/orgs/${orgId}/approvals?status=pending&limit=${APPROVAL_LIMIT}`)
        : null,
      perms.has("tasks.read") ? apiRead<{ available: number }>(`/v1/orgs/${orgId}/credits?changes_only=true`) : null,
    ]);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 403 || e.status === 404)) notFound();
    throw e;
  }

  const t = await getTranslations("dashboard");
  const r = await getTranslations("dashboard.roster");
  const dec = await getTranslations("dashboard.decide");
  const c = await getTranslations("command");
  const b = await getTranslations("business");
  const app = await getTranslations("app");
  const roles = await getTranslations("roles");

  const base = `/app/orgs/${orgId}`;
  const canWrite = perms.has("business.write");
  const canAsk = perms.has("tasks.create");
  const activeMembers = members?.filter((m) => m.status === "active").length;
  const empty =
    data !== null && DASHBOARD_CARDS.every((card) => cardCount(data.summary, card) === 0) && data.due.length === 0;

  const roster = team ? buildRoster(team.agents, team.details) : null;
  const counts = roster ? rosterCounts(roster) : { working: 0, waiting: 0, ready: 0 };
  const live = roster ? rosterIsLive(roster) : false;
  const waiting = team ? team.tasks.filter((x) => x.status === "needs_input").slice(0, 4) : [];

  const today = data?.today ?? new Date().toISOString().slice(0, 10);
  const week = team ? weekActivity(team.tasks, today) : [];
  const weekTotal = week.reduce((n, x) => n + x.finished + x.failed + x.other, 0);
  const weekFinished = week.reduce((n, x) => n + x.finished, 0);
  const oldest = team?.tasks.at(-1);
  const capped =
    team !== null && team.tasks.length >= TASK_LIST_LIMIT && oldest !== undefined && oldest.created_at.slice(0, 10) >= week[0].day;
  const peak = Math.max(1, ...week.map((x) => x.finished + x.failed + x.other));

  const dueSection = data ? (
    <section aria-labelledby="due" className={panel}>
      <h2 id="due" className="text-lg font-medium text-navy">
        {t("dueTitle")}
      </h2>
      <p className="mt-1 text-sm text-text-muted">{t("dueIntro", { days: data.due_window_days })}</p>
      {data.due.length === 0 ? (
        <p className="mt-4 flex items-center gap-2 rounded-xl bg-surface-muted/70 px-3 py-2.5 text-sm text-text-muted">
          <Icon name="check" className="size-4 text-success" />
          {t("dueEmpty", { days: data.due_window_days })}
        </p>
      ) : (
        <ul className="mt-4 divide-y divide-border">
          {data.due.map((item) => {
            const due = dueState(item.due_date, data.today);
            const when =
              due.state === "overdue"
                ? t("overdue", { days: due.days })
                : due.state === "today"
                  ? t("dueToday")
                  : t("dueIn", { days: due.days });
            const context = item.client_name
              ? t("forClient", { name: item.client_name })
              : item.project_name
                ? t("inProject", { name: item.project_name })
                : null;
            return (
              <li key={`${item.kind}-${item.id}`} className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1 py-3">
                <div className="min-w-0">
                  <Link href={dueHref(orgId, item)} className="font-medium break-words text-navy hover:underline">
                    {item.title}
                  </Link>
                  <p className="text-xs text-text-muted">
                    {item.kind === "project" ? t("kindProject") : t("kindDeliverable")} ·{" "}
                    {b(`options.status.${item.status}`)}
                    {context ? ` · ${context}` : ""}
                  </p>
                </div>
                <p className={`text-sm whitespace-nowrap ${due.state === "soon" ? "text-text-muted" : "font-medium text-danger"}`}>
                  {when}
                  <span className="block text-xs font-normal text-text-muted">{formatDate(item.due_date)}</span>
                </p>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  ) : null;

  const requestsSection = data ? (
    <section aria-labelledby="requests" className={panel}>
      <h2 id="requests" className="text-lg font-medium text-navy">
        {t("requestsTitle")}
      </h2>
      <p className="mt-1 text-sm text-text-muted">{t("requestsIntro")}</p>
      {data.open_requests.length === 0 ? (
        <p className="mt-4 flex items-center gap-2 rounded-xl bg-surface-muted/70 px-3 py-2.5 text-sm text-text-muted">
          <Icon name="check" className="size-4 text-success" />
          {t("requestsEmpty")}
        </p>
      ) : (
        <ul className="mt-4 divide-y divide-border">
          {data.open_requests.map((req) => (
            <li key={req.id} className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1 py-3">
              <div className="min-w-0">
                <Link href={`${base}/requests/${req.id}`} className="font-medium break-words text-navy hover:underline">
                  {req.title}
                </Link>
                <p className="text-xs text-text-muted">
                  {b(`options.category.${req.category}`)} · {b(`options.status.${req.status}`)}
                  {req.project_name ? ` · ${t("inProject", { name: req.project_name })}` : ""}
                </p>
              </div>
              <p
                className={`text-sm whitespace-nowrap ${req.priority === "urgent" || req.priority === "high" ? "font-medium text-danger" : "text-text-muted"}`}
              >
                {b(`options.priority.${req.priority}`)}
              </p>
            </li>
          ))}
        </ul>
      )}
      <div className="mt-4 flex flex-wrap gap-4 text-sm">
        <Link href={`${base}/requests`} className="font-medium text-navy hover:underline">
          {t("allRequests")} →
        </Link>
        {canWrite ? (
          <Link href={`${base}/requests/new`} className="text-navy hover:underline">
            {b("kinds.requests.new")}
          </Link>
        ) : null}
      </div>
    </section>
  ) : null;

  return (
    <div className="flex flex-col gap-6">
      <LiveRefresh active={live} />

      {/* ── Heading: who and where, the team's status, the two main actions ── */}
      <section className="flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
        <div className="min-w-0">
          <p className="text-sm text-text-muted">
            {me.display_name ? app("welcomeName", { name: me.display_name }) : app("welcome")}
          </p>
          <h1 className="font-display text-4xl tracking-tight text-navy break-words sm:text-5xl">{membership.org_name}</h1>
          <p className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-text-muted">
            <span>{t("yourRole", { role: roles.has(membership.role) ? roles(membership.role) : membership.role })}</span>
            {activeMembers !== undefined ? (
              <Link href={`${base}/members`} className="hover:text-text hover:underline">
                {t("team", { count: activeMembers })}
              </Link>
            ) : null}
            {roster ? (
              <span className="inline-flex items-center gap-2 rounded-full glass-card px-3 py-1 text-navy">
                <span aria-hidden className={`size-2 rounded-full ${live || counts.waiting > 0 ? "bg-coral" : "bg-success"}`} />
                {live
                  ? r("live", { count: counts.working })
                  : counts.waiting > 0
                    ? r("count.waiting", { count: counts.waiting })
                    : r("allReady")}
              </span>
            ) : null}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {canAsk ? (
            <Link href={`${base}/command`} className={primary}>
              <Icon name="spark" className="size-4" />
              {r("giveTask")}
            </Link>
          ) : null}
        </div>
      </section>

      {/* ── Bento: the AI week, the company in numbers, the week's activity ── */}
      {team || data ? (
        <div className="grid gap-4 lg:grid-cols-2 xl:grid-cols-12">
          {team ? (
            <section
              aria-labelledby="week"
              className="relative flex flex-col justify-between gap-6 overflow-hidden rounded-3xl bg-linear-to-br from-ink-raised to-ink p-6 text-on-ink shadow-lift ring-1 ring-on-ink/10 xl:col-span-4"
            >
              <span aria-hidden className="hero-grid absolute inset-0 opacity-15" />
              <span aria-hidden className="absolute -top-20 -right-16 size-56 rounded-full bg-coral/25 blur-3xl" />
              <div className="relative flex items-start justify-between gap-3">
                <h2 id="week" className="text-sm text-on-ink-muted">
                  {t("week.title")}
                </h2>
                <span className="inline-grid size-9 place-items-center rounded-xl bg-ink-raised text-on-ink-accent">
                  <Icon name="bolt" className="size-4" />
                </span>
              </div>
              <div className="relative">
                <p className="font-display text-6xl tracking-tight tabular-nums">
                  {formatNumber(weekTotal)}
                  {capped ? "+" : ""}
                </p>
                <p className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-sm text-on-ink-muted">
                  <span>{t("week.finished", { count: weekFinished })}</span>
                  {counts.waiting > 0 ? <span className="text-on-ink-accent">{t("week.waiting", { count: counts.waiting })}</span> : null}
                  {live ? <span>{t("week.running", { count: counts.working })}</span> : null}
                </p>
              </div>
              <div className="relative flex flex-wrap gap-2">
                {canAsk ? (
                  <Link
                    href={`${base}/command`}
                    className="inline-flex items-center gap-1.5 rounded-full bg-on-ink px-4 py-2 text-sm font-medium text-ink transition-colors hover:bg-on-ink/90 active:scale-[0.98]"
                  >
                    {t("week.give")}
                    <Icon name="arrowUpRight" className="size-3.5" />
                  </Link>
                ) : null}
                <Link
                  href={`${base}/command`}
                  className="inline-flex items-center gap-1.5 rounded-full border border-on-ink/20 px-4 py-2 text-sm font-medium transition-colors hover:border-on-ink/50 active:scale-[0.98]"
                >
                  {t("week.all")}
                  <Icon name="arrowRight" className="size-3.5" />
                </Link>
              </div>
            </section>
          ) : null}

          {data ? (
            <section aria-label={t("title")} className={team ? "lg:order-last lg:col-span-2 xl:order-none xl:col-span-4" : "lg:col-span-2 xl:col-span-12"}>
              <ul className={`grid h-full grid-cols-2 gap-4 lg:grid-cols-4 ${team ? "xl:grid-cols-2" : ""}`}>
                {DASHBOARD_CARDS.map((card) => {
                  const href = `${base}/${card.kind}${"filter" in card ? `?status=${card.filter}` : ""}`;
                  return (
                    <li key={card.key}>
                      <Link
                        href={href}
                        className="group flex h-full flex-col justify-between gap-3 rounded-2xl glass-card p-4 transition-colors hover:bg-surface"
                      >
                        <span className="flex items-start justify-between gap-2">
                          <span className="text-sm text-text-muted">{t(`cards.${card.key}.label`)}</span>
                          <span className="inline-grid size-8 shrink-0 place-items-center rounded-xl bg-surface-muted text-accent transition-colors group-hover:bg-navy group-hover:text-bg">
                            <Icon name={CARD_ICONS[card.key] ?? "layers"} className="size-4" />
                          </span>
                        </span>
                        <span>
                          <span className="block font-display text-4xl tracking-tight text-navy tabular-nums">
                            {formatNumber(cardCount(data.summary, card))}
                          </span>
                          <span className="mt-1 block text-xs text-text-muted">{t(`cards.${card.key}.hint`)}</span>
                        </span>
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </section>
          ) : null}

          {team ? (
            <section aria-labelledby="chart" className="flex flex-col rounded-3xl glass-card p-6 xl:col-span-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h2 id="chart" className="text-lg font-medium text-navy">
                    {t("chart.title")}
                  </h2>
                  <p className="mt-1 text-sm text-text-muted">{t("chart.intro")}</p>
                </div>
                <ul className="flex flex-col gap-1 text-xs text-text-muted">
                  <li className="flex items-center gap-1.5">
                    <span aria-hidden className="size-2 rounded-full bg-navy" />
                    {t("chart.finished")}
                  </li>
                  <li className="flex items-center gap-1.5">
                    <span aria-hidden className="size-2 rounded-full bg-coral" />
                    {t("chart.other")}
                  </li>
                  {week.some((x) => x.failed > 0) ? (
                    <li className="flex items-center gap-1.5">
                      <span aria-hidden className="size-2 rounded-full bg-text-muted/60" />
                      {t("chart.failed")}
                    </li>
                  ) : null}
                </ul>
              </div>
              <ol className="mt-5 grid flex-1 grid-cols-7 items-end gap-2" aria-label={t("chart.title")}>
                {week.map((x) => {
                  const total = x.finished + x.failed + x.other;
                  const label = weekday.format(new Date(`${x.day}T00:00:00Z`));
                  return (
                    <li key={x.day} className="flex h-full min-h-40 flex-col items-center justify-end gap-1.5">
                      <span className="text-xs text-text-muted tabular-nums">{total > 0 ? total : ""}</span>
                      <span
                        className="flex w-full max-w-9 flex-col overflow-hidden rounded-xl"
                        style={{ height: `${Math.max(6, (total / peak) * 100)}%` }}
                        title={t("chart.day", { day: label, finished: x.finished, failed: x.failed, other: x.other })}
                      >
                        {total === 0 ? (
                          <span className="flex-1 bg-border" />
                        ) : (
                          <>
                            <span className="bg-text-muted/60" style={{ flexGrow: x.failed }} />
                            <span className="bg-coral/80" style={{ flexGrow: x.other }} />
                            <span className="bg-navy" style={{ flexGrow: x.finished }} />
                          </>
                        )}
                      </span>
                      <span className={`text-xs ${x.day === today ? "font-medium text-navy" : "text-text-muted"}`}>{label}</span>
                      <span className="sr-only">{t("chart.day", { day: label, finished: x.finished, failed: x.failed, other: x.other })}</span>
                    </li>
                  );
                })}
              </ol>
              {weekTotal === 0 ? <p className="mt-3 text-xs text-text-muted">{t("chart.empty")}</p> : null}
            </section>
          ) : null}
        </div>
      ) : null}

      {empty && canWrite ? (
        <section aria-labelledby="start" className={`${panel} border-accent/50`}>
          <h2 id="start" className="text-lg font-medium text-navy">
            {t("startTitle")}
          </h2>
          <p className="mt-1 text-sm text-text-muted">{t("startText")}</p>
          <div className="mt-4 flex flex-wrap gap-3">
            <Link href={`${base}/clients/new`} className={primary}>
              {t("startClient")}
            </Link>
            <Link href={`${base}/projects/new`} className={secondary}>
              {t("startProject")}
            </Link>
          </div>
        </section>
      ) : null}

      {/* ── The AI team at work, with the ask box and what waits for you ── */}
      {roster || canAsk ? (
        <div className="grid gap-6 xl:grid-cols-12">
          {roster ? (
            <section aria-labelledby="roster" className="rounded-[2rem] glass-stage p-5 sm:p-7 xl:col-span-8">
              <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <h2 id="roster" className="text-xl font-medium text-navy">
                    {r("title")}
                  </h2>
                  <p className="mt-1 text-sm text-text-muted">{r("intro")}</p>
                </div>
                <ul className="flex flex-wrap gap-1 rounded-full glass-card p-1 text-xs">
                  {(["working", "waiting", "ready"] as const).map((k) => (
                    <li
                      key={k}
                      className={`rounded-full px-3 py-1.5 font-medium ${k === "working" && counts.working > 0 ? "bg-navy text-bg" : k === "waiting" && counts.waiting > 0 ? "bg-accent/10 text-accent" : "text-text-muted"}`}
                    >
                      {r(`count.${k}`, { count: counts[k] })}
                    </li>
                  ))}
                </ul>
              </div>
              <AgentRoster entries={roster} orgId={orgId} />
            </section>
          ) : null}

          <div className={`grid gap-6 lg:grid-cols-2 xl:flex xl:flex-col ${roster ? "xl:col-span-4" : "xl:col-span-12"}`}>
            {canAsk ? (
              <section aria-labelledby="ask" className="relative overflow-hidden rounded-3xl glass-card p-6">
                <span aria-hidden className="hero-grid absolute inset-0 opacity-50" />
                <div className="relative flex flex-col gap-4">
                  <h2 id="ask" className="flex items-center gap-2 text-lg font-medium text-navy">
                    <Icon name="spark" className="size-5 text-accent" />
                    {t("ask.title")}
                  </h2>
                  <form action={`${base}/command`} className="flex flex-col gap-2">
                    <label htmlFor="ask-input" className="sr-only">
                      {t("ask.label")}
                    </label>
                    <textarea
                      id="ask-input"
                      name="ask"
                      required
                      minLength={5}
                      maxLength={4000}
                      rows={3}
                      placeholder={t("ask.placeholder")}
                      className="w-full resize-none rounded-2xl border border-border-strong bg-surface/80 px-3.5 py-3 text-sm text-navy transition-colors placeholder:text-text-muted focus:border-navy focus-visible:outline-none!"
                    />
                    <button type="submit" className={primary}>
                      {t("ask.send")}
                      <Icon name="arrowRight" className="size-4" />
                    </button>
                  </form>
                  <div className="flex flex-col gap-2">
                    <span className="text-xs text-text-muted">{t("ask.try")}</span>
                    <div className="flex flex-wrap gap-2">
                      {(t.raw("ask.suggestions") as string[]).map((q) => (
                        <Link
                          key={q}
                          href={`${base}/command?ask=${encodeURIComponent(q)}`}
                          className="rounded-full border border-border bg-surface/70 px-3 py-1.5 text-xs text-text transition-colors hover:border-border-strong hover:text-navy"
                        >
                          {q}
                        </Link>
                      ))}
                    </div>
                  </div>
                  <p className="text-xs text-text-muted">{t("ask.note")}</p>
                </div>
              </section>
            ) : null}

            {roster ? (
              <section aria-labelledby="decide" className={panel}>
                <h2 id="decide" className="flex items-center gap-2 text-lg font-medium text-navy">
                  <Icon name="bell" className="size-4 text-accent" />
                  {dec("title")}
                </h2>
                <p className="mt-1 text-sm text-text-muted">{dec("intro")}</p>
                {pending && pending.length > 0 ? (
                  <Link
                    href={`${base}/approvals?status=pending`}
                    className="group mt-4 flex items-center justify-between gap-3 rounded-xl border border-accent/40 bg-surface/70 px-3 py-2.5 text-sm font-medium text-navy transition-colors hover:bg-surface"
                  >
                    {dec("approvals", {
                      count: pending.length,
                      more: pending.length >= APPROVAL_LIMIT ? "more" : "exact",
                    })}
                    <Icon name="arrowRight" className="size-4 shrink-0 text-text-muted transition-colors group-hover:text-accent" />
                  </Link>
                ) : null}
                {waiting.length === 0 && !pending?.length ? (
                  <p className="mt-4 flex items-center gap-2 rounded-xl bg-surface-muted/70 px-3 py-2.5 text-sm text-text-muted">
                    <Icon name="check" className="size-4 text-success" />
                    {dec("empty")}
                  </p>
                ) : (
                  <ul className={waiting.length ? "mt-4 flex flex-col gap-2" : "hidden"}>
                    {waiting.map((w) => (
                      <li key={w.id}>
                        <Link
                          href={`${base}/command/${w.id}`}
                          className="group flex items-center justify-between gap-3 rounded-xl border border-accent/40 bg-surface/70 px-3 py-2.5 transition-colors hover:bg-surface"
                        >
                          <span className="min-w-0">
                            <span className="block truncate text-sm font-medium text-navy">{w.title}</span>
                            <span className="text-xs text-text-muted">{dec("asked", { date: formatDateTime(w.created_at) })}</span>
                          </span>
                          <Icon name="arrowRight" className="size-4 shrink-0 text-text-muted transition-colors group-hover:text-accent" />
                        </Link>
                      </li>
                    ))}
                  </ul>
                )}
                {wallet ? (
                  <p className="mt-4 flex items-center justify-between gap-3 border-t border-border pt-3 text-sm">
                    <span className="text-text-muted">{dec("credits")}</span>
                    {perms.has("billing.read") ? (
                      <Link href={`${base}/credits`} className="font-medium text-navy tabular-nums hover:underline">
                        {formatCredits(wallet.available)}
                      </Link>
                    ) : (
                      <span className="font-medium text-navy tabular-nums">{formatCredits(wallet.available)}</span>
                    )}
                  </p>
                ) : null}
              </section>
            ) : null}
          </div>
        </div>
      ) : null}

      {/* ── Recent AI work beside what is due; or the two business lists ── */}
      {team ? (
        <div className="grid gap-6 xl:grid-cols-12">
          <section aria-labelledby="activity" className="rounded-[2rem] glass-stage p-5 sm:p-7 xl:col-span-8">
            <div className="flex flex-wrap items-end justify-between gap-3">
              <div>
                <h2 id="activity" className="text-xl font-medium text-navy">
                  {t("activity.title")}
                </h2>
                <p className="mt-1 text-sm text-text-muted">{t("activity.intro")}</p>
              </div>
              <Link href={`${base}/command`} className="text-sm font-medium text-navy hover:underline">
                {r("allTasks")} →
              </Link>
            </div>
            {team.details.length === 0 ? (
              <p className="mt-5 rounded-xl bg-surface-muted/70 px-3 py-3 text-sm text-text-muted">{t("activity.empty")}</p>
            ) : (
              <div className="mt-5 overflow-x-auto rounded-2xl glass-card">
                <table className="w-full min-w-[34rem] text-sm">
                  <thead>
                    <tr className="border-b border-border text-left text-xs text-text-muted">
                      <th scope="col" className="px-4 py-3 font-medium">{t("activity.task")}</th>
                      <th scope="col" className="px-4 py-3 font-medium">{t("activity.by")}</th>
                      <th scope="col" className="px-4 py-3 font-medium">{t("activity.status")}</th>
                      <th scope="col" className="px-4 py-3 text-right font-medium">{t("activity.when")}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {team.details.map((task) => {
                      const by = handledBy(task, team.agents);
                      const firstKey =
                        task.steps.find((s) => s.kind === "specialist")?.agent_key ??
                        team.agents.find((a) => a.kind === "executive")?.key ??
                        "";
                      return (
                        <tr key={task.id} className="transition-colors hover:bg-surface/60">
                          <td className="max-w-72 px-4 py-3">
                            <Link href={`${base}/command/${task.id}`} className="line-clamp-1 font-medium break-words text-navy hover:underline">
                              {task.title}
                            </Link>
                          </td>
                          <td className="px-4 py-3">
                            <span className="inline-flex items-center gap-2 text-text">
                              <span className="inline-grid size-6 shrink-0 place-items-center rounded-lg bg-surface-muted text-accent">
                                <Icon name={agentIcon(firstKey)} className="size-3.5" />
                              </span>
                              <span className="whitespace-nowrap">{by.join(", ")}</span>
                            </span>
                          </td>
                          <td className="px-4 py-3">
                            <span className={`rounded-full px-2.5 py-1 text-xs font-medium whitespace-nowrap ${statusTone(task.status)}`}>
                              {c(`status.${statusKey(task.status)}`)}
                            </span>
                          </td>
                          <td className="px-4 py-3 text-right text-xs whitespace-nowrap text-text-muted tabular-nums">
                            {formatDateTime(task.created_at)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>
          <div className="grid gap-6 lg:grid-cols-2 xl:flex xl:flex-col xl:col-span-4">
            {dueSection}
            {requestsSection}
          </div>
        </div>
      ) : data ? (
        <div className="grid gap-6 lg:grid-cols-2">
          {dueSection}
          {requestsSection}
        </div>
      ) : null}

      {data ? (
        <p className="text-xs text-text-muted">
          {t("datesNote", { date: formatDate(data.today) })}{" "}
          <Link href="/app/metrics#company" className="text-navy hover:underline">
            {app("howCalculated")} →
          </Link>
        </p>
      ) : null}

      <section aria-labelledby="later" className="rounded-3xl border border-dashed border-border-strong p-5">
        <h2 id="later" className="text-lg font-medium text-navy">
          {t("laterTitle")}
        </h2>
        <p className="mt-1 text-sm text-text-muted">{t("laterIntro")}</p>
        <ul className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
          {LATER.map((k) => (
            <li key={k} className="flex items-center justify-between gap-3 rounded-xl bg-surface-muted/70 px-3 py-2 text-sm">
              <span>{t(`later.${k}.name`)}</span>
              <span className="text-xs whitespace-nowrap text-text-muted">{t(`later.${k}.when`)}</span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

export default function OrgDashboardPage({ params }: Props) {
  return (
    <Suspense fallback={<LoadingText ns="dashboard" k="loading" />}>
      <Dashboard params={params} />
    </Suspense>
  );
}
