"use client";

import { useTranslations } from "next-intl";
import { useId, useState } from "react";
import { FormMessage, SubmitButton, useDraftAction } from "@/components/forms";
import { ANSWER_MAX } from "@/lib/tasks";
import { answerTask } from "../actions";

/** Where a person answers the AI team's question. Sending starts a follow-up task that carries the
 *  first request and the question, so nothing has to be typed again. The text is kept if sending fails. */
export function AnswerForm({ orgId, taskId }: { orgId: string; taskId: string }) {
  const t = useTranslations("command.answer");
  const { state, formAction, onSubmit, values, version } = useDraftAction(answerTask.bind(null, orgId, taskId), {
    answer: "",
  });
  const id = `f${useId()}-answer`;
  const [length, setLength] = useState((values.answer ?? "").length);
  const error = state?.fieldErrors?.answer;

  return (
    <form key={version} action={formAction} onSubmit={onSubmit} className="mt-4 flex flex-col gap-3 border-t border-border pt-4">
      <label htmlFor={id} className="text-sm font-medium text-navy">
        {t("label")}
      </label>
      <textarea
        id={id}
        name="answer"
        rows={4}
        required
        minLength={2}
        maxLength={ANSWER_MAX}
        defaultValue={values.answer ?? ""}
        onChange={(e) => setLength(e.target.value.length)}
        placeholder={t("placeholder")}
        aria-invalid={error ? true : undefined}
        aria-describedby={`${id}-hint${error ? ` ${id}-err` : ""}`}
        className="rounded-xl border border-border-strong bg-surface/80 px-3.5 py-2.5 text-sm transition-colors focus:border-navy"
      />
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-text-muted">
        <span id={`${id}-hint`}>{t("hint")}</span>
        <span aria-live="polite">
          {length} / {ANSWER_MAX}
        </span>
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
