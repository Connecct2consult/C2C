"use client";

import { useTranslations } from "next-intl";
import { useActionState } from "react";
import { Field, FormMessage, SubmitButton } from "@/components/forms";
import { ORG_ROLES } from "@/lib/types";
import { inviteMember, type InviteState } from "../../../actions";

export function InviteForm({ orgId, grantableRoles }: { orgId: string; grantableRoles: string[] }) {
  const [state, action] = useActionState<InviteState, FormData>(inviteMember.bind(null, orgId), undefined);
  const t = useTranslations("members");
  const c = useTranslations("common");
  const roles = useTranslations("roles");
  return (
    <form action={action} className="flex flex-col gap-4 sm:max-w-lg" noValidate>
      <Field label={c("email")} name="email" type="email" required error={state?.fieldErrors?.email} />
      <div className="flex flex-col gap-1">
        <label htmlFor="invite-role" className="text-sm font-medium">
          {c("role")}
        </label>
        <select id="invite-role" name="role" defaultValue="standard_employee" className="rounded-xl border border-border-strong bg-bg px-3.5 py-2.5 text-sm transition-colors focus:border-navy">
          {ORG_ROLES.filter((r) => grantableRoles.includes(r)).map((r) => (
            <option key={r} value={r}>
              {roles(r)}
            </option>
          ))}
        </select>
      </div>
      <FormMessage state={state} />
      {state?.acceptUrl ? (
        <input readOnly value={state.acceptUrl} aria-label={t("invitationLink")} className="rounded-md border border-border bg-surface-muted px-3 py-2 font-mono text-xs" />
      ) : null}
      <div>
        <SubmitButton pendingText={t("inviting")}>{t("createInvitation")}</SubmitButton>
      </div>
    </form>
  );
}
