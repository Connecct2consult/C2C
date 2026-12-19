"use client";

import { useTranslations } from "next-intl";
import { useId } from "react";
import { FormMessage, SubmitButton, useDraftAction } from "@/components/forms";
import { COMMENT_MAX } from "@/lib/approvals";
import { decideApproval } from "../actions";

/** Approve, reject or ask for changes, with an optional comment (needed when asking for changes). */
export function DecideForm({ orgId, approvalId }: { orgId: string; approvalId: string }) {
  const t = useTranslations("approvals");
  const { state, formAction, onSubmit, values, version } = useDraftAction(
    decideApproval.bind(null, orgId, approvalId),
    { decision: "approved", comment: "" },
  );
  const id = `f${useId()}`;
  const error = state?.fieldErrors?.comment;

  return (
    <form key={version} action={formAction} onSubmit={onSubmit} className="flex flex-col gap-4">
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-sm font-medium">{t("decisionLabel")}</legend>
        {(["approved", "rejected", "changes_requested"] as const).map((d) => (
          <label key={d} className="flex items-start gap-2 text-sm">
            <input type="radio" name="decision" value={d} defaultChecked={(values.decision ?? "approved") === d} className="mt-1" />
            <span>
              <span className="font-medium">{t(`decision.${d}`)}</span>
              <span className="block text-xs text-text-muted">{t(`decisionHint.${d}`)}</span>
            </span>
          </label>
        ))}
      </fieldset>
      <div className="flex flex-col gap-1.5">
        <label htmlFor={`${id}-comment`} className="text-sm font-medium">
          {t("commentLabel")}
        </label>
        <textarea
          id={`${id}-comment`}
          name="comment"
          rows={3}
          maxLength={COMMENT_MAX}
          defaultValue={values.comment ?? ""}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? `${id}-err` : undefined}
          className="rounded-xl border border-border-strong bg-bg px-3.5 py-2.5 text-sm transition-colors focus:border-navy"
        />
        {error ? (
          <span id={`${id}-err`} role="alert" className="text-sm text-danger">
            {error}
          </span>
        ) : null}
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <SubmitButton pendingText={t("deciding")}>{t("submit")}</SubmitButton>
        <FormMessage state={state?.fieldErrors ? undefined : state} />
      </div>
    </form>
  );
}
