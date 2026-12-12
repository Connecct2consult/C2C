import Link from "next/link";
import { Suspense } from "react";
import { api } from "@/lib/api";
import { roleLabel, type Me } from "@/lib/types";
import { CreateOrgForm } from "./create-org-form";

export const metadata = { title: "Overview" };

async function Overview() {
  const me = await api<Me>("/v1/me");
  return (
    <div className="flex flex-col gap-8">
      <section>
        <h1 className="text-2xl font-semibold">Welcome{me.display_name ? `, ${me.display_name}` : ""}</h1>
        <p className="text-text-muted">Signed in as {me.email}</p>
      </section>
      {me.memberships.length > 0 ? (
        <section aria-labelledby="orgs">
          <h2 id="orgs" className="mb-3 text-lg font-medium">
            Your organizations
          </h2>
          <ul className="grid gap-3 sm:grid-cols-2">
            {me.memberships.map((m) => (
              <li key={m.org_id} className="rounded-lg border border-border bg-surface p-4">
                <p className="font-medium">{m.org_name}</p>
                <p className="text-sm text-text-muted">{roleLabel(m.role)}</p>
                <Link href={`/app/orgs/${m.org_id}/members`} className="mt-2 inline-block text-sm text-accent">
                  Members →
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      <section aria-labelledby="create" className="rounded-lg border border-border bg-surface p-6">
        <h2 id="create" className="mb-1 text-lg font-medium">
          {me.memberships.length ? "Create another organization" : "Create your organization"}
        </h2>
        <p className="mb-4 text-sm text-text-muted">You will be its owner and can invite your team.</p>
        <CreateOrgForm />
      </section>
    </div>
  );
}

export default function AppHome() {
  return (
    <Suspense fallback={<p className="text-text-muted">Loading your workspace…</p>}>
      <Overview />
    </Suspense>
  );
}
