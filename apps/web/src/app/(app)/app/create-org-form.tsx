"use client";

import { useTranslations } from "next-intl";
import { useActionState } from "react";
import { Field, FormMessage, SubmitButton } from "@/components/forms";
import { createOrg } from "./actions";

export function CreateOrgForm() {
  const [state, action] = useActionState(createOrg, undefined);
  const t = useTranslations("app");
  return (
    <form action={action} className="flex max-w-md flex-col gap-4" noValidate>
      <Field label={t("orgName")} name="name" required minLength={2} maxLength={200} error={state?.fieldErrors?.name} />
      <FormMessage state={state} />
      <div>
        <SubmitButton pendingText={t("creating")}>{t("createOrg")}</SubmitButton>
      </div>
    </form>
  );
}
