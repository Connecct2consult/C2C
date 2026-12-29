import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { AgentBot } from "@/components/app/agent-bot";
import { AgentPhoto } from "@/components/app/agent-photo";
import { LoadingText } from "@/components/loading";
import { ApiError, apiRead } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { faceChoices } from "@/lib/faces";
import { uiPermissions } from "@/lib/navigation";
import type { TeamMember } from "@/lib/tasks";
import type { Me } from "@/lib/types";
import { RenameEmployeeForm } from "./rename-form";

type Props = PageProps<"/app/orgs/[orgId]/team/[key]">;

export async function generateMetadata() {
  return { title: (await getTranslations("team"))("title") };
}

async function Employee({ params }: Pick<Props, "params">) {
  const { orgId, key } = await params;
  if (!isUuid(orgId)) notFound();
  const me = await apiRead<Me>("/v1/me");
  const membership = me.memberships.find((m) => m.org_id === orgId);
  const perms = uiPermissions(membership?.role ?? "");
  if (!perms.has("tasks.read")) notFound();
  let team: TeamMember[];
  try {
    team = await apiRead<TeamMember[]>(`/v1/orgs/${orgId}/team`);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 403 || e.status === 404)) notFound();
    throw e;
  }
  const employee = team.find((m) => m.key === key && m.ready);
  if (!employee) notFound();
  const t = await getTranslations("team");
  return (
    <div className="flex max-w-xl flex-col gap-6">
      <Link href={`/app/orgs/${orgId}/team`} className="text-sm text-text-muted hover:underline">
        {t("back")}
      </Link>
      <div className="flex flex-col gap-5 sm:flex-row sm:items-center">
        <AgentPhoto face={employee.face} name={employee.name} />
        <div className="min-w-0">
          <h1 className="flex items-center gap-3 font-display text-3xl break-words text-navy">
            {employee.name}
            <AgentBot face={employee.face} />
          </h1>
          <p className="text-sm font-medium text-text-muted">{employee.title}</p>
          <p className="mt-2 text-sm text-text-muted">{employee.description}</p>
          <p className="mt-2 text-xs text-text-muted">{t("photoNote", { name: employee.name })}</p>
        </div>
      </div>
      {/* The API refuses changes from anyone else. */}
      {perms.has("settings.manage") ? (
        <section aria-labelledby="edit-title" className="rounded-2xl glass-card p-6">
          <h2 id="edit-title" className="text-lg font-medium text-navy">{t("editTitle")}</h2>
          <p className="mt-1 mb-4 text-sm text-text-muted">{t("editIntro", { title: employee.title })}</p>
          <RenameEmployeeForm
            orgId={orgId}
            agentKey={employee.key}
            name={employee.name}
            face={employee.face}
            faces={faceChoices(team, employee.key)}
          />
        </section>
      ) : null}
    </div>
  );
}

export default function EmployeePage({ params }: Props) {
  return (
    <Suspense fallback={<LoadingText ns="team" k="loading" />}>
      <Employee params={params} />
    </Suspense>
  );
}
