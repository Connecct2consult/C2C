"use client";

import { useActionState } from "react";
import { Field, FormMessage, SubmitButton } from "@/components/forms";
import { ORG_ROLES } from "@/lib/types";
import { inviteMember, type InviteState } from "../../../actions";

export function InviteForm({ orgId, grantableRoles }: { orgId: string; grantableRoles: string[] }) {
  const [state, action] = useActionState<InviteState, FormData>(inviteMember.bind(null, orgId), undefined);
  return (
    <form action={action} className="flex flex-col gap-4 sm:max-w-lg" noValidate>
      <Field label="Email" name="email" type="email" required error={state?.fieldErrors?.email} />
      <div className="flex flex-col gap-1">
        <label htmlFor="invite-role" className="text-sm font-medium">
          Role
        </label>
        <select id="invite-role" name="role" defaultValue="standard_employee" className="rounded-md border border-border bg-surface px-3 py-2 text-sm">
          {ORG_ROLES.filter((r) => grantableRoles.includes(r.key)).map((r) => (
            <option key={r.key} value={r.key}>
              {r.label}
            </option>
          ))}
        </select>
      </div>
      <FormMessage state={state} />
      {state?.acceptUrl ? (
        <input readOnly value={state.acceptUrl} aria-label="Invitation link" className="rounded-md border border-border bg-surface-muted px-3 py-2 font-mono text-xs" />
      ) : null}
      <div>
        <SubmitButton pendingText="Inviting…">Create invitation</SubmitButton>
      </div>
    </form>
  );
}
