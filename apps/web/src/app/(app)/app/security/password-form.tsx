"use client";

import { useTranslations } from "next-intl";
import { useActionState } from "react";
import { Field, FormMessage, SubmitButton } from "@/components/forms";
import { changePassword } from "./actions";

export function ChangePassword() {
  const [state, action] = useActionState(changePassword, undefined);
  const t = useTranslations("password");
  return (
    <form action={action} className="flex flex-col gap-4 sm:max-w-md" noValidate>
      <Field label={t("current")} name="current" type="password" autoComplete="current-password" required error={state?.fieldErrors?.current} />
      <Field label={t("new")} name="password" type="password" autoComplete="new-password" minLength={8} required error={state?.fieldErrors?.password} />
      <Field label={t("confirm")} name="confirm" type="password" autoComplete="new-password" required error={state?.fieldErrors?.confirm} />
      <FormMessage state={state?.fieldErrors ? undefined : state} />
      <div>
        <SubmitButton pendingText={t("saving")}>{t("save")}</SubmitButton>
      </div>
    </form>
  );
}
