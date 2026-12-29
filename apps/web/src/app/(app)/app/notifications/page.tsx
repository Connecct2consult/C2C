import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { AgentBot } from "@/components/app/agent-bot";
import { LoadingText } from "@/components/loading";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { type AppNotification, NOTIFICATIONS_PAGE_SIZE, kindKey, notificationHref } from "@/lib/notifications";
import { fullName } from "@/lib/tasks";
import type { ApiSchemas } from "@/lib/types";
import { markAllRead, openNotification, savePreferences } from "./actions";

type Page = ApiSchemas["NotificationPage"];
type Preference = ApiSchemas["Preference"];
type Props = PageProps<"/app/notifications">;
const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v) ?? "";

export async function generateMetadata() {
  return { title: (await getTranslations("notifications"))("title") };
}

async function Notifications({ searchParams }: Pick<Props, "searchParams">) {
  const sp = await searchParams;
  const unreadOnly = one(sp.show) === "unread";
  const page = Math.max(1, Math.min(1000, Number.parseInt(one(sp.page), 10) || 1));
  const qs = new URLSearchParams({
    limit: String(NOTIFICATIONS_PAGE_SIZE),
    offset: String((page - 1) * NOTIFICATIONS_PAGE_SIZE),
  });
  if (unreadOnly) qs.set("unread_only", "true");
  const [data, prefs] = await Promise.all([
    api<Page>(`/v1/me/notifications?${qs}`),
    api<Preference[]>("/v1/me/notification-preferences"),
  ]);
  const t = await getTranslations("notifications");
  const b = await getTranslations("business");
  const roles = await getTranslations("roles");
  const pages = Math.max(1, Math.ceil(data.total / NOTIFICATIONS_PAGE_SIZE));
  const href = (p: number, show = unreadOnly) => {
    const q = new URLSearchParams();
    if (show) q.set("show", "unread");
    if (p > 1) q.set("page", String(p));
    const s = q.toString();
    return `/app/notifications${s ? `?${s}` : ""}`;
  };
  const text = (n: AppNotification) => {
    const detail = n.detail ?? "";
    return t(`kind.${kindKey(n.kind)}`, {
      subject: n.subject ?? "",
      agent: n.agent_name && n.agent_title ? fullName({ name: n.agent_name, title: n.agent_title }) : "none",
      status: b.has(`options.status.${detail}`) ? b(`options.status.${detail}`) : detail,
      role: roles.has(detail) ? roles(detail) : detail,
      kind: t.has(`supportKinds.${detail}`) ? t(`supportKinds.${detail}`) : t("supportKinds.clients"),
      outcome: t.has(`approvalOutcome.${detail}`) ? t(`approvalOutcome.${detail}`) : detail,
    });
  };
  const offered = prefs.map((p) => p.kind);

  return (
    <div className="flex flex-col gap-8">
      <div>
        <h1 className="font-display text-3xl text-navy">{t("title")}</h1>
        <p className="mt-1 max-w-2xl text-sm text-text-muted">{t("intro")}</p>
      </div>

      <section aria-labelledby="ntf-list" className="flex flex-col gap-3">
        <h2 id="ntf-list" className="sr-only">
          {t("title")}
        </h2>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <nav aria-label={t("filter")} className="flex gap-2">
            {[false, true].map((u) => (
              <Link
                key={String(u)}
                href={href(1, u)}
                aria-current={u === unreadOnly ? "page" : undefined}
                className={`rounded-md border px-3 py-1.5 text-sm ${u === unreadOnly ? "border-accent bg-surface font-medium" : "border-border hover:bg-surface-muted"}`}
              >
                {u ? t("unread") : t("all")}
              </Link>
            ))}
          </nav>
          <div className="flex items-center gap-3">
            <p role="status" className="text-sm text-text-muted">
              {t("unreadCount", { count: data.unread })}
            </p>
            {data.unread > 0 ? (
              <form action={markAllRead}>
                <button
                  type="submit"
                  className="rounded-md border border-border bg-surface px-3 py-1.5 text-sm font-medium hover:bg-surface-muted"
                >
                  {t("markAll")}
                </button>
              </form>
            ) : null}
          </div>
        </div>

        {data.items.length === 0 ? (
          <p className="rounded-2xl border border-dashed border-border-strong p-8 text-center text-sm text-text-muted">
            {unreadOnly ? t("emptyUnread") : t("empty")}
          </p>
        ) : (
          <ul className="flex flex-col divide-y divide-border rounded-2xl glass-card">
            {data.items.map((n) => (
              <li key={n.id} className="flex flex-wrap items-start justify-between gap-3 px-4 py-3">
                <div className="flex min-w-0 flex-1 basis-64 items-start gap-3">
                  <span
                    aria-hidden="true"
                    className={`mt-1.5 size-2 shrink-0 rounded-full ${n.read_at ? "bg-transparent" : "bg-accent"}`}
                  />
                  {n.agent_face ? <AgentBot face={n.agent_face} className="size-8" /> : null}
                  <div className="min-w-0">
                    <p className={`break-words ${n.read_at ? "" : "font-medium"}`}>
                      {n.read_at ? null : <span className="sr-only">{t("unreadMark")}: </span>}
                      {text(n)}
                    </p>
                    <p className="text-xs text-text-muted">
                      {n.org_name ?? t("staffArea")} · {formatDateTime(n.created_at)} UTC
                    </p>
                  </div>
                </div>
                <form action={openNotification.bind(null, n.id, notificationHref(n))}>
                  <button
                    type="submit"
                    className="rounded-md border border-border px-3 py-1.5 text-sm text-navy hover:bg-surface-muted"
                  >
                    {t("open")}
                  </button>
                </form>
              </li>
            ))}
          </ul>
        )}
        {pages > 1 ? (
          <nav aria-label={t("pages")} className="flex flex-wrap items-center gap-3 text-sm">
            {page > 1 ? (
              <Link href={href(page - 1)} className="text-navy hover:underline">
                ← {t("previous")}
              </Link>
            ) : null}
            <span className="text-text-muted">{t("pageOf", { page, pages })}</span>
            {page < pages ? (
              <Link href={href(page + 1)} className="text-navy hover:underline">
                {t("next")} →
              </Link>
            ) : null}
          </nav>
        ) : null}
      </section>

      <section id="prefs" aria-labelledby="ntf-prefs" className="rounded-2xl glass-card p-6">
        <h2 id="ntf-prefs" className="text-lg font-medium">
          {t("prefsTitle")}
        </h2>
        <p className="mt-1 mb-4 max-w-2xl text-sm text-text-muted">{t("prefsIntro")}</p>
        <form action={savePreferences.bind(null, offered)} className="flex flex-col gap-3">
          <fieldset className="flex flex-col gap-2">
            <legend className="sr-only">{t("prefsTitle")}</legend>
            {prefs.map((p) => (
              <label key={p.kind} className="flex items-start gap-2 text-sm">
                <input type="checkbox" name={p.kind} defaultChecked={p.in_app} className="mt-0.5" />
                {t(`kindName.${kindKey(p.kind)}`)}
              </label>
            ))}
          </fieldset>
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="submit"
              className="rounded-full bg-navy px-5 py-2 text-sm font-medium text-bg shadow-soft transition-colors hover:bg-navy/90 active:scale-[0.98]"
            >
              {t("prefsSave")}
            </button>
            {one(sp.saved) === "1" ? (
              <p role="status" className="text-sm">
                {t("prefsSaved")}
              </p>
            ) : null}
          </div>
        </form>
      </section>
    </div>
  );
}

export default function NotificationsPage({ searchParams }: Props) {
  return (
    <Suspense fallback={<LoadingText ns="notifications" k="loading" />}>
      <Notifications searchParams={searchParams} />
    </Suspense>
  );
}
