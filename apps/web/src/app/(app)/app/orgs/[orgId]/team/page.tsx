import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { AgentRoster } from "@/components/app/agent-roster";
import { LiveRefresh } from "@/components/app/live-refresh";
import { LoadingText } from "@/components/loading";
import { ApiError, apiRead } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { uiPermissions } from "@/lib/navigation";
import { buildRoster, rosterIsLive } from "@/lib/roster";
import type { Task, TaskSummary, TeamMember } from "@/lib/tasks";
import type { Me } from "@/lib/types";

type Props = PageProps<"/app/orgs/[orgId]/team">;

/** How many of the person's newest requests the cards are built from (as on the overview page). */
const NEWEST = 8;

export async function generateMetadata() {
  return { title: (await getTranslations("team"))("title") };
}

async function Team({ params }: Pick<Props, "params">) {
  const { orgId } = await params;
  if (!isUuid(orgId)) notFound();
  const me = await apiRead<Me>("/v1/me");
  const membership = me.memberships.find((m) => m.org_id === orgId);
  const perms = uiPermissions(membership?.role ?? "");
  if (!perms.has("tasks.read")) notFound();

  let team: TeamMember[];
  let details: Task[];
  try {
    const [members, tasks] = await Promise.all([
      apiRead<TeamMember[]>(`/v1/orgs/${orgId}/team`),
      apiRead<TaskSummary[]>(`/v1/orgs/${orgId}/tasks`),
    ]);
    team = members;
    details = await Promise.all(tasks.slice(0, NEWEST).map((x) => apiRead<Task>(`/v1/orgs/${orgId}/tasks/${x.id}`)));
  } catch (e) {
    if (e instanceof ApiError && (e.status === 403 || e.status === 404)) notFound();
    throw e;
  }
  const t = await getTranslations("team");
  const roster = buildRoster(team, details);

  return (
    <div className="flex flex-col gap-6">
      <LiveRefresh active={rosterIsLive(roster)} />
      <div>
        <h1 className="font-display text-3xl text-navy">{t("title")}</h1>
        <p className="mt-1 max-w-2xl text-sm text-text-muted">{t("intro")}</p>
      </div>
      <AgentRoster
        entries={roster}
        orgId={orgId}
        canAsk={perms.has("tasks.create")}
        canRename={perms.has("settings.manage")}
      />
    </div>
  );
}

export default function TeamPage({ params }: Props) {
  return (
    <Suspense fallback={<LoadingText ns="team" k="loading" />}>
      <Team params={params} />
    </Suspense>
  );
}
