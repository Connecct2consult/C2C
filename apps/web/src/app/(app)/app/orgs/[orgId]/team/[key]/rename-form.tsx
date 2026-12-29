"use client";

import { useTranslations } from "next-intl";
import { AgentBot } from "@/components/app/agent-bot";
import { AgentPhoto } from "@/components/app/agent-photo";
import { Field, FormMessage, SubmitButton, useDraftAction } from "@/components/forms";
import { renameEmployee } from "../actions";

export function RenameEmployeeForm({
  orgId,
  agentKey,
  name,
  face,
  faces,
}: {
  orgId: string;
  agentKey: string;
  name: string;
  face: string;
  /** The faces this employee can have, its own first. */
  faces: readonly string[];
}) {
  const { state, formAction, onSubmit, values, version } = useDraftAction(renameEmployee.bind(null, orgId, agentKey), { name, face });
  const t = useTranslations("team");
  const c = useTranslations("common");
  return (
    <form key={version} action={formAction} onSubmit={onSubmit} className="flex flex-col gap-4" noValidate>
      <Field
        label={t("nameLabel")}
        name="name"
        defaultValue={values.name ?? ""}
        maxLength={30}
        autoComplete="off"
        error={state?.fieldErrors?.name}
      />
      <p className="text-xs text-text-muted">{t("nameHint")}</p>
      <fieldset>
        <legend className="mb-2 text-sm font-medium">{t("faceLabel")}</legend>
        <div className="grid grid-cols-3 gap-2 sm:grid-cols-4">
          {faces.map((f, i) => (
            <label
              key={f}
              className="flex cursor-pointer flex-col items-center gap-1 rounded-xl border border-border p-2 transition-colors hover:border-border-strong has-checked:border-navy has-checked:bg-surface-muted has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-accent"
            >
              <input type="radio" name="face" value={f} defaultChecked={values.face === f} className="sr-only" />
              <span className="sr-only">{t("faceOption", { n: i + 1 })}</span>
              <AgentPhoto face={f} className="aspect-square w-full" />
              <AgentBot face={f} className="size-10" />
            </label>
          ))}
        </div>
      </fieldset>
      <p className="text-xs text-text-muted">{t("faceHint")}</p>
      <FormMessage state={state?.fieldErrors ? undefined : state} />
      <div>
        <SubmitButton pendingText={c("saving")}>{c("save")}</SubmitButton>
      </div>
    </form>
  );
}
