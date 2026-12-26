"use client";

import { useTranslations } from "next-intl";
import { useId } from "react";
import { Field, FormMessage, SubmitButton, useDraftAction } from "@/components/forms";
import { COMMON_CURRENCIES, KINDS } from "@/lib/finance";
import { createFinanceRecord, updateFinanceRecord } from "./actions";

export type LinkOption = { id: string; label: string };

const inputClass = "rounded-xl border border-border-strong bg-bg px-3.5 py-2.5 text-sm transition-colors focus:border-navy";

/** Add or change one income or expense. After a failed save the form keeps what was typed. */
export function FinanceRecordForm({
  orgId,
  recordId,
  values,
  clients,
  projects,
  today,
  submitLabel,
}: {
  orgId: string;
  recordId: string | null;
  values: Record<string, string | null>;
  clients: LinkOption[];
  projects: LinkOption[];
  today: string;
  submitLabel: string;
}) {
  const save = recordId ? updateFinanceRecord.bind(null, orgId, recordId) : createFinanceRecord.bind(null, orgId);
  const { state, formAction, onSubmit, values: shown, version } = useDraftAction(save, values);
  const t = useTranslations("finance");
  const c = useTranslations("common");
  const formId = useId();
  const id = (name: string) => `f${formId}-${name}`;
  const err = (name: string) => state?.fieldErrors?.[name];
  const errorProps = (name: string) =>
    err(name) ? { "aria-invalid": true as const, "aria-describedby": `${id(name)}-err` } : {};
  const message = (name: string) =>
    err(name) ? (
      <span id={`${id(name)}-err`} className="text-xs text-danger">
        {err(name)}
      </span>
    ) : null;
  const currency = shown.currency ?? "USD";
  const currencies = COMMON_CURRENCIES.includes(currency as (typeof COMMON_CURRENCIES)[number])
    ? COMMON_CURRENCIES
    : [currency, ...COMMON_CURRENCIES];
  const listId = id("currencies");

  return (
    <form key={version} action={formAction} onSubmit={onSubmit} className="flex flex-col gap-4 sm:max-w-xl" noValidate>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label={t("fieldDate")}
          name="entry_date"
          type="date"
          defaultValue={shown.entry_date ?? today}
          min="2000-01-01"
          required
          error={err("entry_date")}
        />
        <div className="flex flex-col gap-1">
          <label htmlFor={id("kind")} className="text-sm font-medium">
            {t("fieldKind")}
          </label>
          <select id={id("kind")} name="kind" defaultValue={shown.kind ?? "expense"} className={inputClass} {...errorProps("kind")}>
            {KINDS.map((k) => (
              <option key={k} value={k}>
                {t(`kinds.${k}`)}
              </option>
            ))}
          </select>
          {message("kind")}
        </div>
      </div>
      <Field
        label={t("fieldCategory")}
        name="category"
        defaultValue={shown.category ?? ""}
        required
        maxLength={80}
        placeholder={t("categoryHint")}
        autoComplete="off"
        error={err("category")}
      />
      <div className="grid gap-4 sm:grid-cols-[2fr_1fr]">
        <Field
          label={t("fieldAmount")}
          name="amount"
          inputMode="decimal"
          defaultValue={shown.amount ?? ""}
          required
          maxLength={18}
          placeholder="1,250.00"
          autoComplete="off"
          error={err("amount")}
        />
        <div className="flex flex-col gap-1">
          <label htmlFor={id("currency")} className="text-sm font-medium">
            {t("fieldCurrency")}
          </label>
          <input
            id={id("currency")}
            name="currency"
            list={listId}
            defaultValue={currency}
            maxLength={3}
            autoComplete="off"
            className={`${inputClass} uppercase`}
            {...errorProps("currency")}
          />
          <datalist id={listId}>
            {currencies.map((code) => (
              <option key={code} value={code} />
            ))}
          </datalist>
          <p className="text-xs text-text-muted">{t("currencyHint")}</p>
          {message("currency")}
        </div>
      </div>
      <div className="flex flex-col gap-1">
        <label htmlFor={id("description")} className="text-sm font-medium">
          {t("fieldDescription")}
        </label>
        <textarea
          id={id("description")}
          name="description"
          defaultValue={shown.description ?? ""}
          maxLength={1000}
          rows={3}
          className={inputClass}
          {...errorProps("description")}
        />
        {message("description")}
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        {(
          [
            ["client_id", t("fieldClient"), clients],
            ["project_id", t("fieldProject"), projects],
          ] as const
        ).map(([name, label, options]) => (
          <div key={name} className="flex flex-col gap-1">
            <label htmlFor={id(name)} className="text-sm font-medium">
              {label}
            </label>
            <select id={id(name)} name={name} defaultValue={shown[name] ?? ""} className={inputClass}>
              <option value="">{t("noLink")}</option>
              {options.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.label}
                </option>
              ))}
            </select>
          </div>
        ))}
      </div>
      <FormMessage state={state} />
      <div>
        <SubmitButton pendingText={c("saving")}>{submitLabel}</SubmitButton>
      </div>
    </form>
  );
}
