import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { notFound } from "next/navigation";
import { ApiError, api } from "@/lib/api";
import { uiPermissions } from "@/lib/navigation";
import { LoadingText } from "@/components/loading";
import { type Me, type Member, ORG_ROLES } from "@/lib/types";
import { InviteForm } from "./invite-form";
import { RoleSelect } from "./role-select";

export async function generateMetadata() {
  return { title: (await getTranslations("members"))("title") };
}

async function Members({ params }: { params: PageProps<"/app/orgs/[orgId]/members">["params"] }) {
  const { orgId } = await params;
  let members: Member[];
  try {
    members = await api<Member[]>(`/v1/orgs/${orgId}/members`);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 404 || e.status === 422)) notFound();
    throw e;
  }
  const me = await api<Me>("/v1/me");
  const t = await getTranslations("members");
  const c = await getTranslations("common");
  const roles = await getTranslations("roles");
  const membership = me.memberships.find((m) => m.org_id === orgId);
  const perms = uiPermissions(membership?.role ?? "");
  // Owners may grant any role; admins everything except owner (the API enforces this anyway).
  const grantable = membership?.role === "org_owner" ? [...ORG_ROLES] : ORG_ROLES.filter((r) => r !== "org_owner");

  return (
    <div className="flex flex-col gap-8">
      <div>
        <nav aria-label="Breadcrumb" className="text-sm text-text-muted">
          {membership?.org_name ?? t("breadcrumbOrg")} / {t("title")}
        </nav>
        <h1 className="text-2xl font-semibold">{t("title")}</h1>
      </div>
      <div className="overflow-x-auto rounded-lg border border-border bg-surface">
        <table className="w-full text-sm">
          <thead className="bg-surface-muted text-start text-text-muted">
            <tr>
              <th scope="col" className="px-4 py-2 text-start font-medium">{c("email")}</th>
              <th scope="col" className="px-4 py-2 text-start font-medium">{c("role")}</th>
            </tr>
          </thead>
          <tbody>
            {members.map((m) => (
              <tr key={m.id} className="border-t border-border">
                <td className="px-4 py-2">{m.email}</td>
                <td className="px-4 py-2">
                  {perms.has("members.manage_roles") ? <RoleSelect orgId={orgId} memberId={m.id} current={m.role} /> : roles.has(m.role) ? roles(m.role) : m.role}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {perms.has("members.invite") ? (
        <section aria-labelledby="invite" className="rounded-lg border border-border bg-surface p-6">
          <h2 id="invite" className="mb-4 text-lg font-medium">
            {t("inviteTitle")}
          </h2>
          <InviteForm orgId={orgId} grantableRoles={grantable} />
        </section>
      ) : null}
    </div>
  );
}

export default function MembersPage({ params }: PageProps<"/app/orgs/[orgId]/members">) {
  return (
    <Suspense fallback={<LoadingText ns="members" k="loading" />}>
      <Members params={params} />
    </Suspense>
  );
}
