"use client";

import { useTranslations } from "next-intl";
import { useId } from "react";
import { FormMessage, SubmitButton, useDraftAction } from "@/components/forms";
import { NOTE_MAX } from "@/lib/tasks";
import { addNote } from "../actions";

const input = "rounded-xl border border-border-strong bg-bg px-3.5 py-2.5 text-sm transition-colors focus:border-navy";

/** Adds a note the AI team keeps in mind. The text is kept if saving fails. */
export function NoteForm({
  orgId,
  canCompany,
  agents,
}: {
  orgId: string;
  canCompany: boolean;
  agents: { key: string; name: string }[];
}) {
  const t = useTranslations("command.notes");
  const { state, formAction, onSubmit, values, version } = useDraftAction(addNote.bind(null, orgId), {
    content: "",
    scope: "personal",
    agent_key: "",
  });
  const id = `f${useId()}`;
  const error = state?.fieldErrors?.content;

  return (
    <form key={version} action={formAction} onSubmit={onSubmit} className="flex flex-col gap-4">
      <div className="flex flex-col gap-1.5">
        <label htmlFor={`${id}-content`} className="text-sm font-medium">
          {t("label")}
        </label>
        <textarea
          id={`${id}-content`}
          name="content"
          rows={3}
          required
          minLength={3}
          maxLength={NOTE_MAX}
          defaultValue={values.content ?? ""}
          placeholder={t("placeholder")}
          aria-invalid={error ? true : undefined}
          aria-describedby={`${id}-hint${error ? ` ${id}-err` : ""}`}
          className={input}
        />
        <span id={`${id}-hint`} className="text-xs text-text-muted">
          {t("hint", { max: NOTE_MAX })}
        </span>
        {error ? (
          <span id={`${id}-err`} role="alert" className="text-sm text-danger">
            {error}
          </span>
        ) : null}
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        {canCompany ? (
          <fieldset className="flex flex-col gap-1.5">
            <legend className="mb-1.5 text-sm font-medium">{t("scopeLabel")}</legend>
            {(["personal", "company"] as const).map((s) => (
              <label key={s} className="flex items-center gap-2 text-sm">
                <input type="radio" name="scope" value={s} defaultChecked={(values.scope ?? "personal") === s} />
                {s === "personal" ? t("scopePersonal") : t("scopeCompany")}
              </label>
            ))}
          </fieldset>
        ) : (
          <input type="hidden" name="scope" value="personal" />
        )}
        <div className="flex flex-col gap-1.5">
          <label htmlFor={`${id}-agent`} className="text-sm font-medium">
            {t("agentLabel")}
          </label>
          <select id={`${id}-agent`} name="agent_key" defaultValue={values.agent_key ?? ""} className={input}>
            <option value="">{t("agentAll")}</option>
            {agents.map((a) => (
              <option key={a.key} value={a.key}>
                {a.name}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <SubmitButton pendingText={t("saving")}>{t("save")}</SubmitButton>
        <FormMessage state={state?.fieldErrors ? undefined : state} />
      </div>
    </form>
  );
}
