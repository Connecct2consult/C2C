"use client";

import { useTranslations } from "next-intl";
import { useActionState, useId, useState } from "react";
import { type Draft, Field, type FormState, FormMessage, SubmitButton, useDraftAction } from "@/components/forms";
import { ACTIVITY_KINDS, INTERESTS, SOURCES, STAGES } from "@/lib/sales";
import { deleteLead, logActivity, saveLead } from "./actions";

const inputClass = "rounded-xl border border-border-strong bg-bg px-3.5 py-2.5 text-sm transition-colors focus:border-navy";

function Labeled({
  id,
  label,
  hint,
  error,
  children,
}: {
  id: string;
  label: string;
  hint?: string;
  error?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      {children}
      {hint ? (
        <span id={`${id}-hint`} className="text-xs text-text-muted">
          {hint}
        </span>
      ) : null}
      {error ? (
        <span id={`${id}-err`} className="text-xs text-danger">
          {error}
        </span>
      ) : null}
    </div>
  );
}

function describe(id: string, hint?: string, error?: string) {
  const ids = [hint ? `${id}-hint` : null, error ? `${id}-err` : null].filter(Boolean).join(" ");
  return { "aria-describedby": ids || undefined, "aria-invalid": error ? true : undefined };
}

export type LeadValues = Record<string, string | null | undefined>;

const DEFAULTS = { stage: "new", source: "other", interest: "other" } as const;

/** Add or edit a lead. `staff` is who can own leads; the API checks every value again. */
export function LeadForm({
  leadId,
  values,
  staff,
  submitLabel,
}: {
  leadId: string | null;
  values: LeadValues;
  staff: { id: string; label: string }[];
  submitLabel: string;
}) {
  // A failed save keeps what was typed; a successful one shows the saved lead.
  const { state, formAction, onSubmit, values: shown, version } = useDraftAction(saveLead.bind(null, leadId), values);
  return (
    <LeadFormBody
      key={version}
      action={formAction}
      onSubmit={onSubmit}
      state={state}
      values={shown}
      staff={staff}
      submitLabel={submitLabel}
    />
  );
}

function LeadFormBody({
  action,
  onSubmit,
  state,
  values,
  staff,
  submitLabel,
}: {
  action: (formData: FormData) => void;
  onSubmit: React.FormEventHandler<HTMLFormElement>;
  state: FormState;
  values: Draft;
  staff: { id: string; label: string }[];
  submitLabel: string;
}) {
  const t = useTranslations("sales");
  const c = useTranslations("common");
  const formId = useId();
  const [stage, setStage] = useState(values.stage ?? "new");
  const err = (k: string) => state?.fieldErrors?.[k];
  const v = (k: string) => values[k] ?? "";
  const id = (k: string) => `f${formId}-${k}`;

  const select = (name: "stage" | "source" | "interest", options: readonly string[]) => (
    <Labeled id={id(name)} label={t(`fields.${name}`)} error={err(name)}>
      <select
        id={id(name)}
        name={name}
        defaultValue={v(name) || DEFAULTS[name]}
        onChange={name === "stage" ? (e) => setStage(e.target.value) : undefined}
        className={inputClass}
        {...describe(id(name), undefined, err(name))}
      >
        {options.map((o) => (
          <option key={o} value={o}>
            {t(`options.${name}.${o}`)}
          </option>
        ))}
      </select>
    </Labeled>
  );

  return (
    <form action={action} onSubmit={onSubmit} className="flex flex-col gap-4" noValidate>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label={t("fields.name")} name="name" defaultValue={v("name")} required maxLength={120} error={err("name")} autoComplete="off" />
        <Field label={t("fields.company")} name="company" defaultValue={v("company")} maxLength={160} error={err("company")} autoComplete="off" />
        <Field label={t("fields.email")} name="email" type="email" defaultValue={v("email")} maxLength={254} error={err("email")} autoComplete="off" />
        <Field label={t("fields.phone")} name="phone" type="tel" defaultValue={v("phone")} maxLength={40} error={err("phone")} autoComplete="off" />
        {select("stage", STAGES)}
        {select("source", SOURCES)}
        {select("interest", INTERESTS)}
        <Labeled id={id("owner_id")} label={t("fields.owner_id")} hint={t("hints.owner_id")} error={err("owner_id")}>
          <select
            id={id("owner_id")}
            name="owner_id"
            defaultValue={v("owner_id")}
            className={inputClass}
            {...describe(id("owner_id"), t("hints.owner_id"), err("owner_id"))}
          >
            <option value="">{t("unassigned")}</option>
            {staff.map((s) => (
              <option key={s.id} value={s.id}>
                {s.label}
              </option>
            ))}
          </select>
        </Labeled>
        <Labeled
          id={id("estimated_value")}
          label={t("fields.estimated_value")}
          hint={t("hints.estimated_value")}
          error={err("estimated_value")}
        >
          <input
            id={id("estimated_value")}
            name="estimated_value"
            inputMode="decimal"
            defaultValue={v("estimated_value")}
            maxLength={18}
            autoComplete="off"
            className={inputClass}
            {...describe(id("estimated_value"), t("hints.estimated_value"), err("estimated_value"))}
          />
        </Labeled>
        <Labeled id={id("currency")} label={t("fields.currency")} hint={t("hints.currency")} error={err("currency")}>
          <input
            id={id("currency")}
            name="currency"
            defaultValue={v("currency")}
            maxLength={3}
            autoComplete="off"
            className={`${inputClass} uppercase`}
            {...describe(id("currency"), t("hints.currency"), err("currency"))}
          />
        </Labeled>
        <Field
          label={t("fields.next_follow_up")}
          name="next_follow_up"
          type="date"
          defaultValue={v("next_follow_up")}
          error={err("next_follow_up")}
        />
      </div>
      {stage === "lost" ? (
        <Labeled id={id("lost_reason")} label={t("fields.lost_reason")} hint={t("hints.lost_reason")} error={err("lost_reason")}>
          <input
            id={id("lost_reason")}
            name="lost_reason"
            defaultValue={v("lost_reason")}
            maxLength={500}
            autoComplete="off"
            className={inputClass}
            {...describe(id("lost_reason"), t("hints.lost_reason"), err("lost_reason"))}
          />
        </Labeled>
      ) : null}
      <Labeled id={id("notes")} label={t("fields.notes")} error={err("notes")}>
        <textarea
          id={id("notes")}
          name="notes"
          defaultValue={v("notes")}
          maxLength={4000}
          rows={4}
          className={inputClass}
          {...describe(id("notes"), undefined, err("notes"))}
        />
      </Labeled>
      <FormMessage state={state} />
      <div>
        <SubmitButton pendingText={c("saving")}>{submitLabel}</SubmitButton>
      </div>
    </form>
  );
}

export function ActivityForm({ leadId }: { leadId: string }) {
  // After a successful log the form starts empty; after a failed one it keeps what was typed.
  const { state, formAction: action, onSubmit, values: draft, version } = useDraftAction(logActivity.bind(null, leadId), {});
  const t = useTranslations("sales");
  const c = useTranslations("common");
  const formId = useId();
  const id = (k: string) => `a${formId}-${k}`;
  const err = (k: string) => state?.fieldErrors?.[k];
  return (
    <form key={version} action={action} onSubmit={onSubmit} className="flex flex-col gap-3" noValidate>
      <div className="grid gap-3 sm:grid-cols-[10rem_1fr]">
        <Labeled id={id("kind")} label={t("logKind")} error={err("kind")}>
          <select id={id("kind")} name="kind" defaultValue={draft.kind ?? "note"} className={inputClass}>
            {ACTIVITY_KINDS.map((k) => (
              <option key={k} value={k}>
                {t(`options.kind.${k}`)}
              </option>
            ))}
          </select>
        </Labeled>
        <Labeled id={id("happened_at")} label={t("logWhen")} hint={t("logWhenHint")} error={err("happened_at")}>
          <input
            id={id("happened_at")}
            name="happened_at"
            type="datetime-local"
            defaultValue={draft.happened_at ?? ""}
            className={inputClass}
            {...describe(id("happened_at"), t("logWhenHint"), err("happened_at"))}
          />
        </Labeled>
      </div>
      <Labeled id={id("summary")} label={t("logSummary")} error={err("summary")}>
        <textarea
          id={id("summary")}
          name="summary"
          defaultValue={draft.summary ?? ""}
          rows={3}
          maxLength={2000}
          required
          className={inputClass}
          {...describe(id("summary"), undefined, err("summary"))}
        />
      </Labeled>
      <FormMessage state={state} />
      <div>
        <SubmitButton pendingText={c("saving")}>{t("logButton")}</SubmitButton>
      </div>
    </form>
  );
}

export function DeleteLeadForm({ leadId }: { leadId: string }) {
  const [state, action, pending] = useActionState(deleteLead.bind(null, leadId), undefined);
  const [sure, setSure] = useState(false);
  const t = useTranslations("sales");
  return (
    <form action={action} className="flex flex-col gap-3">
      <p className="text-sm text-text-muted">{t("deleteHint")}</p>
      <label className="flex items-start gap-2 text-sm">
        <input type="checkbox" className="mt-0.5" checked={sure} onChange={(e) => setSure(e.target.checked)} />
        {t("deleteConfirm")}
      </label>
      <FormMessage state={state} />
      <div>
        <button
          type="submit"
          disabled={!sure || pending}
          className="rounded-md border border-danger px-4 py-2 text-sm font-medium text-danger disabled:opacity-50"
        >
          {t("deleteButton")}
        </button>
      </div>
    </form>
  );
}
