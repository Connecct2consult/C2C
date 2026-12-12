"use client";

import { useTranslations } from "next-intl";
import { useActionState } from "react";
import { Field, FormMessage, SubmitButton } from "@/components/forms";
import { renameOrg } from "../../../actions";

export function RenameForm({ orgId, name }: { orgId: string; name: string }) {
  const [state, action] = useActionState(renameOrg.bind(null, orgId), undefined);
  const t = useTranslations("settings");
  const c = useTranslations("common");
  return (
    <form action={action} className="flex flex-col gap-4 sm:max-w-lg" noValidate>
      <Field label={t("nameLabel")} name="name" defaultValue={name} required minLength={2} maxLength={200} error={state?.fieldErrors?.name} />
      <FormMessage state={state} />
      <div>
        <SubmitButton pendingText={c("saving")}>{c("save")}</SubmitButton>
      </div>
    </form>
  );
}
