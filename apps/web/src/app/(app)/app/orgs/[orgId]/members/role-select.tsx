"use client";

import { useActionState } from "react";
import { FormMessage, SubmitButton } from "@/components/forms";
import { ORG_ROLES } from "@/lib/types";
import { changeRole } from "../../../actions";

export function RoleSelect({ orgId, memberId, current }: { orgId: string; memberId: string; current: string }) {
  const [state, action] = useActionState(changeRole.bind(null, orgId, memberId), undefined);
  return (
    <form action={action} className="flex flex-wrap items-center gap-2">
      <label className="sr-only" htmlFor={`role-${memberId}`}>
        Role
      </label>
      <select id={`role-${memberId}`} name="role" defaultValue={current} className="rounded-md border border-border bg-surface px-2 py-1 text-sm">
        {ORG_ROLES.map((r) => (
          <option key={r.key} value={r.key}>
            {r.label}
          </option>
        ))}
      </select>
      <SubmitButton pendingText="Saving…">Save</SubmitButton>
      <FormMessage state={state} />
    </form>
  );
}
