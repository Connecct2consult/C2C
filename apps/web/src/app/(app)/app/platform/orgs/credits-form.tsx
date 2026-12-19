"use client";

import { useTranslations } from "next-intl";
import { useActionState, useId } from "react";
import { FormMessage, SubmitButton } from "@/components/forms";
import { adjustCredits } from "./actions";

const inputClass = "rounded-md border border-border bg-surface px-2 py-1 text-sm";

/** A small form under each organisation (staff with platform.config.manage). */
export function CreditsForm({ orgId, idempotencyKey }: { orgId: string; idempotencyKey: string }) {
  const t = useTranslations("staff");
  const [state, formAction] = useActionState(adjustCredits.bind(null, orgId, idempotencyKey), undefined);
  const id = `c${useId()}`;
  return (
    <details className="mt-1">
      <summary className="cursor-pointer text-xs text-accent">{t("creditsAdjust")}</summary>
      <form action={formAction} className="mt-2 flex flex-col gap-2">
        <label htmlFor={`${id}-amount`} className="text-xs font-medium">
          {t("creditsAmount")}
        </label>
        <input id={`${id}-amount`} name="amount" type="number" step="0.001" min="-100000" max="100000" required className={inputClass} />
        <label htmlFor={`${id}-reason`} className="text-xs font-medium">
          {t("creditsReason")}
        </label>
        <input id={`${id}-reason`} name="reason" minLength={3} maxLength={300} required className={inputClass} />
        <FormMessage state={state} />
        <div>
          <SubmitButton pendingText={t("creditsSaving")}>{t("creditsSave")}</SubmitButton>
        </div>
      </form>
    </details>
  );
}
