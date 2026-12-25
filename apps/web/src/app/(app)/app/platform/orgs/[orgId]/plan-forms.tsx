"use client";

import { useTranslations } from "next-intl";
import { useActionState, useId } from "react";
import { FormMessage, SubmitButton, useDraftAction } from "@/components/forms";
import { FEATURES } from "@/lib/plans";
import { changeFeatures, endPlan, startPlan } from "../../plans/actions";

const inputClass = "rounded-md border border-border bg-surface px-2 py-1 text-sm";

/** Start, change or end a company's plan (staff with platform.config.manage). */
export function PlanForms({
  orgId,
  idempotencyKey,
  plans,
  current,
  features,
}: {
  orgId: string;
  idempotencyKey: string;
  plans: { key: string; name: string }[];
  current: string | null;
  features: string[] | null;
}) {
  const t = useTranslations("plans");
  const id = useId();
  const start = useDraftAction(startPlan.bind(null, orgId, idempotencyKey), {});
  const [ended, endAction] = useActionState(endPlan.bind(null, orgId), undefined);
  const [changed, changeAction] = useActionState(changeFeatures.bind(null, orgId), undefined);
  const field = (name: string, label: string, max: number) => (
    <>
      <label htmlFor={`${id}-${name}`} className="text-xs font-medium">
        {label}
      </label>
      <input id={`${id}-${name}`} name={name} maxLength={max} defaultValue={start.values[name] ?? ""} className={inputClass} />
    </>
  );
  return (
    <>
      <details className="mt-1">
        <summary className="cursor-pointer text-xs text-accent">{current ? t("change") : t("start")}</summary>
        <form key={start.version} action={start.formAction} onSubmit={start.onSubmit} className="mt-2 flex max-w-md flex-col gap-2">
          <label htmlFor={`${id}-plan`} className="text-xs font-medium">
            {t("plan")}
          </label>
          <select id={`${id}-plan`} name="plan" defaultValue={start.values.plan ?? undefined} className={inputClass}>
            {plans.map((p) => (
              <option key={p.key} value={p.key}>
                {p.name}
              </option>
            ))}
          </select>
          <p className="text-xs text-text-muted">{t("ownTerms")}</p>
          {field("monthly", t("monthly"), 12)}
          {field("credits", t("credits"), 12)}
          <fieldset className="flex flex-col gap-1">
            <legend className="text-xs font-medium">{t("ownFeatures")}</legend>
            <label className="flex items-center gap-2 text-xs">
              <input type="checkbox" name="own_features" defaultChecked={start.values.own_features === "on"} />
              {t("ownFeaturesHelp")}
            </label>
            {FEATURES.map((f) => (
              <label key={f} className="ml-5 flex items-center gap-2 text-xs">
                <input type="checkbox" name={`feature_${f}`} defaultChecked={start.values[`feature_${f}`] === "on"} />
                {t(`feature.${f}`)}
              </label>
            ))}
          </fieldset>
          {field("note", t("note"), 300)}
          <p className="text-xs text-text-muted">{current ? t("changeHelp") : t("startHelp")}</p>
          <FormMessage state={start.state} />
          <div>
            <SubmitButton pendingText={t("saving")}>{current ? t("change") : t("start")}</SubmitButton>
          </div>
        </form>
      </details>
      {current ? (
        <details className="mt-1">
          <summary className="cursor-pointer text-xs text-accent">{t("changeFeatures")}</summary>
          <form action={changeAction} className="mt-2 flex max-w-md flex-col gap-2">
            <p className="text-xs text-text-muted">{t("changeFeaturesHelp")}</p>
            {FEATURES.map((f) => (
              <label key={f} className="flex items-center gap-2 text-xs">
                <input type="checkbox" name={`feature_${f}`} defaultChecked={features?.includes(f) ?? false} />
                {t(`feature.${f}`)}
              </label>
            ))}
            <label htmlFor={`${id}-features-reason`} className="text-xs font-medium">
              {t("reason")}
            </label>
            <input id={`${id}-features-reason`} name="reason" minLength={3} maxLength={300} required className={inputClass} />
            <FormMessage state={changed} />
            <div>
              <SubmitButton pendingText={t("saving")}>{t("changeFeatures")}</SubmitButton>
            </div>
          </form>
        </details>
      ) : null}
      {current ? (
        <details className="mt-1">
          <summary className="cursor-pointer text-xs text-danger">{t("end")}</summary>
          <form action={endAction} className="mt-2 flex max-w-md flex-col gap-2">
            <p className="text-xs text-text-muted">{t("endHelp")}</p>
            <label htmlFor={`${id}-reason`} className="text-xs font-medium">
              {t("reason")}
            </label>
            <input id={`${id}-reason`} name="reason" minLength={3} maxLength={300} required className={inputClass} />
            <FormMessage state={ended} />
            <div>
              <SubmitButton pendingText={t("saving")}>{t("end")}</SubmitButton>
            </div>
          </form>
        </details>
      ) : null}
    </>
  );
}
