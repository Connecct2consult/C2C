import { Suspense } from "react";
import { notFound } from "next/navigation";
import { ApiError, api } from "@/lib/api";
import { uiPermissions } from "@/lib/navigation";
import { type Me, type Member, ORG_ROLES, roleLabel } from "@/lib/types";
import { InviteForm } from "./invite-form";
import { RoleSelect } from "./role-select";

export const metadata = { title: "Members" };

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
  const membership = me.memberships.find((m) => m.org_id === orgId);
  const perms = uiPermissions(membership?.role ?? "");
  // Owners may grant any role; admins everything except owner (the API enforces this anyway).
  const grantable = membership?.role === "org_owner" ? ORG_ROLES.map((r) => r.key) : ORG_ROLES.filter((r) => r.key !== "org_owner").map((r) => r.key);

  return (
    <div className="flex flex-col gap-8">
      <div>
        <nav aria-label="Breadcrumb" className="text-sm text-text-muted">
          {membership?.org_name ?? "Organization"} / Members
        </nav>
        <h1 className="text-2xl font-semibold">Members</h1>
      </div>
      <div className="overflow-x-auto rounded-lg border border-border bg-surface">
        <table className="w-full text-sm">
          <thead className="bg-surface-muted text-start text-text-muted">
            <tr>
              <th scope="col" className="px-4 py-2 text-start font-medium">Email</th>
              <th scope="col" className="px-4 py-2 text-start font-medium">Role</th>
            </tr>
          </thead>
          <tbody>
            {members.map((m) => (
              <tr key={m.id} className="border-t border-border">
                <td className="px-4 py-2">{m.email}</td>
                <td className="px-4 py-2">
                  {perms.has("members.manage_roles") ? <RoleSelect orgId={orgId} memberId={m.id} current={m.role} /> : roleLabel(m.role)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {perms.has("members.invite") ? (
        <section aria-labelledby="invite" className="rounded-lg border border-border bg-surface p-6">
          <h2 id="invite" className="mb-4 text-lg font-medium">
            Invite a member
          </h2>
          <InviteForm orgId={orgId} grantableRoles={grantable} />
        </section>
      ) : null}
    </div>
  );
}

export default function MembersPage({ params }: PageProps<"/app/orgs/[orgId]/members">) {
  return (
    <Suspense fallback={<p className="text-text-muted">Loading members…</p>}>
      <Members params={params} />
    </Suspense>
  );
}
