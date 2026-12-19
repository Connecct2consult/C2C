"use client";

import { useTranslations } from "next-intl";
import { useActionState } from "react";
import { useFormStatus } from "react-dom";
import { FormMessage, type FormState } from "@/components/forms";
import { setSelfApproval } from "./actions";

function Button({ allowed }: { allowed: boolean }) {
  const t = useTranslations("approvals.policies");
  const { pending } = useFormStatus();
  return (
    <button
      type="submit"
      disabled={pending}
      aria-pressed={allowed}
      className="rounded-full border border-border-strong px-3 py-1 text-xs transition-colors hover:border-navy disabled:opacity-60"
    >
      {pending ? t("saving") : allowed ? t("turnOff") : t("turnOn")}
    </button>
  );
}

/** Switches self-approval on or off for one kind of action (owners and admins). */
export function PolicyToggle({ orgId, actionType, allowed }: { orgId: string; actionType: string; allowed: boolean }) {
  const [state, action] = useActionState(
    async (): Promise<FormState> => setSelfApproval(orgId, actionType, !allowed),
    undefined,
  );
  return (
    <form action={action} className="flex flex-col items-end gap-1">
      <Button allowed={allowed} />
      <FormMessage state={state} />
    </form>
  );
}
