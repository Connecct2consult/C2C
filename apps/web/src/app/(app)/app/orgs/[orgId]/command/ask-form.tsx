"use client";

import { useTranslations } from "next-intl";
import { useId, useState } from "react";
import { FormMessage, SubmitButton, useDraftAction } from "@/components/forms";
import { REQUEST_MAX, REQUEST_MIN } from "@/lib/tasks";
import { createTask } from "./actions";

/** Where a person writes what they need. The text is kept if sending fails. */
export function AskForm({ orgId, initial = "" }: { orgId: string; initial?: string }) {
  const t = useTranslations("command");
  const { state, formAction, onSubmit, values, version } = useDraftAction(createTask.bind(null, orgId), {
    request: initial,
  });
  const id = `f${useId()}-request`;
  const [length, setLength] = useState((values.request ?? "").length);
  const error = state?.fieldErrors?.request;

  return (
    <form key={version} action={formAction} onSubmit={onSubmit} className="flex flex-col gap-3">
      <label htmlFor={id} className="text-sm font-medium">
        {t("askLabel")}
      </label>
      <textarea
        id={id}
        name="request"
        rows={5}
        autoFocus={Boolean(initial)}
        required
        minLength={REQUEST_MIN}
        maxLength={REQUEST_MAX}
        defaultValue={values.request ?? ""}
        onChange={(e) => setLength(e.target.value.length)}
        placeholder={t("askPlaceholder")}
        aria-invalid={error ? true : undefined}
        aria-describedby={`${id}-hint${error ? ` ${id}-err` : ""}`}
        className="rounded-xl border border-border-strong bg-bg px-3.5 py-2.5 text-sm transition-colors focus:border-navy"
      />
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-text-muted">
        <span id={`${id}-hint`}>{t("askHint")}</span>
        <span aria-live="polite">{t("count", { n: length, max: REQUEST_MAX })}</span>
      </div>
      {error ? (
        <span id={`${id}-err`} className="text-xs text-danger">
          {error}
        </span>
      ) : null}
      <FormMessage state={state} />
      <div>
        <SubmitButton pendingText={t("sending")}>{t("send")}</SubmitButton>
      </div>
    </form>
  );
}
