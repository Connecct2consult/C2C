"use client";

import { useTranslations } from "next-intl";
import { useId } from "react";
import { FormMessage, SubmitButton, useDraftAction } from "@/components/forms";
import { FEATURES, type Plan, fromCents } from "@/lib/plans";
import { savePlan } from "./actions";

const input = "rounded-md border border-border bg-surface px-3 py-2 text-sm";

export function PlanForm({ plan }: { plan: Plan }) {
  const t = useTranslations("plans");
  const id = useId();
  const { state, formAction, onSubmit, values, version } = useDraftAction(savePlan.bind(null, plan.key), {
    name: plan.name,
    description: plan.description,
    monthly: fromCents(plan.monthly_cents),
    setup: fromCents(plan.setup_cents),
    credits: plan.monthly_credits === null ? "" : String(plan.monthly_credits),
    carry_over: plan.carry_over ? "on" : null,
    available: plan.available ? "on" : null,
    ...Object.fromEntries(FEATURES.map((f) => [`feature_${f}`, plan.features.includes(f) ? "on" : null])),
  });
  const field = (name: string, label: string, props: React.InputHTMLAttributes<HTMLInputElement> = {}) => (
    <div className="flex flex-col gap-1">
      <label htmlFor={`${id}-${name}`} className="text-sm font-medium">
        {label}
      </label>
      <input id={`${id}-${name}`} name={name} defaultValue={values[name] ?? ""} className={input} {...props} />
    </div>
  );
  const box = (name: string, label: string) => (
    <label key={name} className="flex items-center gap-2 text-sm">
      <input type="checkbox" name={name} defaultChecked={values[name] === "on"} className="size-4" />
      {label}
    </label>
  );
  return (
    <form key={version} action={formAction} onSubmit={onSubmit} className="flex flex-col gap-4">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {field("name", t("name"), { required: true, maxLength: 60 })}
        {field("monthly", t("monthly"), { inputMode: "decimal", placeholder: t("agreedEach") })}
        {field("setup", t("setup"), { inputMode: "decimal", placeholder: t("none") })}
        {field("credits", t("credits"), { inputMode: "decimal", placeholder: t("notDecided") })}
      </div>
      {field("description", t("description"), { maxLength: 300 })}
      <fieldset className="flex flex-wrap gap-x-6 gap-y-2">
        <legend className="mb-1 text-sm font-medium">{t("includes")}</legend>
        {FEATURES.map((f) => box(`feature_${f}`, t(`feature.${f}`)))}
      </fieldset>
      <div className="flex flex-wrap gap-x-6 gap-y-2">
        {box("carry_over", t("carryOver"))}
        {box("available", t("available"))}
      </div>
      <FormMessage state={state} />
      <div>
        <SubmitButton pendingText={t("saving")}>{t("save")}</SubmitButton>
      </div>
    </form>
  );
}
