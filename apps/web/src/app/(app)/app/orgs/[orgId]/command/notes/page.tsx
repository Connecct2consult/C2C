import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { ApiError, api } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { formatDateTime } from "@/lib/format";
import { uiPermissions } from "@/lib/navigation";
import { type AINote, type Agent, fullName } from "@/lib/tasks";
import type { Me } from "@/lib/types";
import { DeleteNote } from "./delete-note";
import { NoteForm } from "./note-form";

type Props = PageProps<"/app/orgs/[orgId]/command/notes">;

export async function generateMetadata() {
  return { title: (await getTranslations("command.notes"))("title") };
}

async function Notes({ params }: Pick<Props, "params">) {
  const { orgId } = await params;
  if (!isUuid(orgId)) notFound();
  const me = await api<Me>("/v1/me");
  const membership = me.memberships.find((m) => m.org_id === orgId);
  if (!membership) notFound();
  const perms = uiPermissions(membership.role);
  if (!perms.has("tasks.read")) notFound();

  let notes: AINote[];
  let agents: Agent[];
  try {
    [notes, agents] = await Promise.all([
      api<AINote[]>(`/v1/orgs/${orgId}/ai/notes`),
      api<Agent[]>(`/v1/orgs/${orgId}/agents`),
    ]);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 403 || e.status === 404)) notFound();
    throw e;
  }
  const t = await getTranslations("command.notes");
  const names = Object.fromEntries(agents.map((a) => [a.key, fullName(a)]));
  const groups = [
    { key: "company", title: t("companyTitle"), hint: t("companyHint"), items: notes.filter((n) => n.scope === "company") },
    { key: "personal", title: t("personalTitle"), hint: t("personalHint"), items: notes.filter((n) => n.scope === "personal") },
  ];

  return (
    <div className="flex max-w-3xl flex-col gap-6">
      <div>
        <h1 className="font-display text-3xl text-navy">{t("title")}</h1>
        <p className="mt-1 text-sm text-text-muted">{t("intro")}</p>
      </div>

      {perms.has("tasks.create") ? (
        <section className="rounded-2xl glass-card p-6" aria-labelledby="add-note-title">
          <h2 id="add-note-title" className="mb-4 text-lg font-medium text-navy">
            {t("addTitle")}
          </h2>
          <NoteForm
            orgId={orgId}
            canCompany={perms.has("settings.manage")}
            agents={agents.map((a) => ({ key: a.key, name: fullName(a) }))}
          />
        </section>
      ) : (
        <p className="text-sm">{t("readOnly")}</p>
      )}

      {groups.map((g) => (
        <section key={g.key} aria-labelledby={`notes-${g.key}`} className="flex flex-col gap-2">
          <h2 id={`notes-${g.key}`} className="text-lg font-medium text-navy">
            {g.title}
          </h2>
          <p className="text-xs text-text-muted">{g.hint}</p>
          {g.items.length === 0 ? (
            <p className="text-sm text-text-muted">{t("none")}</p>
          ) : (
            <ul className="divide-y divide-border rounded-2xl glass-card">
              {g.items.map((n) => (
                <li key={n.id} className="flex flex-wrap items-start justify-between gap-3 px-4 py-3">
                  <div className="min-w-0 flex-1">
                    <p className="text-sm break-words whitespace-pre-line">{n.content}</p>
                    <p className="mt-1 text-xs text-text-muted">
                      {n.agent_key ? t("forAgent", { name: names[n.agent_key] ?? n.agent_key }) : t("forAll")}
                      {" · "}
                      {formatDateTime(n.created_at)}
                    </p>
                  </div>
                  {n.can_delete ? <DeleteNote orgId={orgId} noteId={n.id} /> : null}
                </li>
              ))}
            </ul>
          )}
        </section>
      ))}

      <p className="text-xs text-text-muted">{t("limits")}</p>
      <Link href={`/app/orgs/${orgId}/command`} className="text-sm text-navy hover:underline">
        ← {(await getTranslations("command"))("title")}
      </Link>
    </div>
  );
}

export default function NotesPage({ params }: Props) {
  return (
    <Suspense fallback={<LoadingText ns="command.notes" k="loading" />}>
      <Notes params={params} />
    </Suspense>
  );
}
