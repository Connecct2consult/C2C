"use client";

import { useTranslations } from "next-intl";
import { useId } from "react";
import { FormMessage, SubmitButton, useDraftAction } from "@/components/forms";
import { openSupportAccess } from "./actions";

const HOURS = ["1", "8", "24", "72", "168"] as const;
const inputClass = "rounded-xl border border-border-strong bg-bg px-3.5 py-2.5 text-sm transition-colors focus:border-navy";

export function OpenSupportForm({ orgId }: { orgId: string }) {
  // After a successful save the form starts empty again; after a failed one it keeps what was typed.
  const { state, formAction, onSubmit, values, version } = useDraftAction(openSupportAccess.bind(null, orgId), {});
  const t = useTranslations("support");
  const c = useTranslations("common");
  const base = `s${useId()}`;
  const err = (k: string) => state?.fieldErrors?.[k];
  const describe = (k: string, hint?: boolean) => {
    const ids = [hint ? `${base}-${k}-hint` : null, err(k) ? `${base}-${k}-err` : null].filter(Boolean).join(" ");
    return { "aria-describedby": ids || undefined, "aria-invalid": err(k) ? true : undefined };
  };
  return (
    <form key={version} action={formAction} onSubmit={onSubmit} className="flex flex-col gap-4 sm:max-w-xl" noValidate>
      <div className="flex flex-col gap-1">
        <label htmlFor={`${base}-reason`} className="text-sm font-medium">
          {t("reason")}
        </label>
        <textarea
          id={`${base}-reason`}
          name="reason"
          rows={3}
          maxLength={500}
          required
          defaultValue={values.reason ?? ""}
          className={inputClass}
          {...describe("reason", true)}
        />
        <span id={`${base}-reason-hint`} className="text-xs text-text-muted">
          {t("reasonHint")}
        </span>
        {err("reason") ? (
          <span id={`${base}-reason-err`} className="text-xs text-danger">
            {err("reason")}
          </span>
        ) : null}
      </div>
      <div className="flex flex-col gap-1">
        <label htmlFor={`${base}-hours`} className="text-sm font-medium">
          {t("hours")}
        </label>
        <select
          id={`${base}-hours`}
          name="hours"
          defaultValue={values.hours ?? "8"}
          className={`${inputClass} sm:max-w-48`}
          {...describe("hours")}
        >
          {HOURS.map((h) => (
            <option key={h} value={h}>
              {t(`hoursOptions.${h}`)}
            </option>
          ))}
        </select>
        {err("hours") ? (
          <span id={`${base}-hours-err`} className="text-xs text-danger">
            {err("hours")}
          </span>
        ) : null}
      </div>
      <FormMessage state={state} />
      <div>
        <SubmitButton pendingText={c("saving")}>{t("open")}</SubmitButton>
      </div>
    </form>
  );
}
