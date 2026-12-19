"use client";

import { useTranslations } from "next-intl";
import { useId } from "react";
import { Field, FormMessage, SubmitButton, useDraftAction } from "@/components/forms";
import type { FieldDef } from "@/lib/business";
import { saveRecord } from "./actions";

export type LinkOption = { id: string; label: string };

const inputClass = "rounded-xl border border-border-strong bg-bg px-3.5 py-2.5 text-sm transition-colors focus:border-navy";

/** Create or edit form for one business record; fields come from the kind's description. */
export function RecordForm({
  orgId,
  kind,
  recordId,
  fields,
  values,
  linkOptions,
  submitLabel,
}: {
  orgId: string;
  kind: string;
  recordId: string | null;
  fields: readonly FieldDef[];
  values: Record<string, string | null>;
  linkOptions: Record<string, LinkOption[]>;
  submitLabel: string;
}) {
  // On a failed save the form shows what was typed; after a successful one, the saved values.
  const { state, formAction: action, onSubmit, values: shown, version } = useDraftAction(
    saveRecord.bind(null, orgId, kind, recordId),
    values,
  );
  const t = useTranslations("business");
  const c = useTranslations("common");
  const formId = useId();

  return (
    <form key={version} action={action} onSubmit={onSubmit} className="flex flex-col gap-4 sm:max-w-xl" noValidate>
      {fields.map((f) => {
        const label = t(`fields.${f.name}`);
        const error = state?.fieldErrors?.[f.name];
        const value = shown[f.name] ?? "";
        const id = `f${formId}-${f.name}`;
        const errorProps = error ? { "aria-invalid": true, "aria-describedby": `${id}-err` } : {};
        if (f.type === "text" || f.type === "email" || f.type === "tel" || f.type === "date")
          return (
            <Field
              key={f.name}
              label={label}
              name={f.name}
              type={f.type}
              defaultValue={value}
              required={f.required}
              maxLength={f.max}
              error={error}
              autoComplete="off"
            />
          );
        return (
          <div key={f.name} className="flex flex-col gap-1">
            <label htmlFor={id} className="text-sm font-medium">
              {label}
            </label>
            {f.type === "textarea" ? (
              <textarea id={id} name={f.name} defaultValue={value} maxLength={f.max} rows={4} className={inputClass} {...errorProps} />
            ) : f.type === "select" ? (
              <select id={id} name={f.name} defaultValue={value || f.initial} className={inputClass} {...errorProps}>
                {f.options?.map((o) => (
                  <option key={o} value={o}>
                    {t(`options.${f.name}.${o}`)}
                  </option>
                ))}
              </select>
            ) : (
              <select id={id} name={f.name} defaultValue={value} className={inputClass} {...errorProps}>
                {f.required ? null : <option value="">{t("ui.noLink")}</option>}
                {(linkOptions[f.name] ?? []).map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.label}
                  </option>
                ))}
              </select>
            )}
            {error ? (
              <span id={`${id}-err`} className="text-xs text-danger">
                {error}
              </span>
            ) : null}
          </div>
        );
      })}
      <FormMessage state={state} />
      <div>
        <SubmitButton pendingText={c("saving")}>{submitLabel}</SubmitButton>
      </div>
    </form>
  );
}
