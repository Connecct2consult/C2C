"use client";

import { useTranslations } from "next-intl";
import { useActionState } from "react";
import { Field, FormMessage, SubmitButton } from "@/components/forms";
import { verifyMfaLogin } from "../../actions";

export function MfaCodeForm({ next }: { next: string }) {
  const [state, action] = useActionState(verifyMfaLogin, undefined);
  const t = useTranslations("mfa");
  return (
    <form action={action} className="flex flex-col gap-4" noValidate>
      <h1 className="text-xl font-semibold">{t("verifyTitle")}</h1>
      <p className="text-sm text-text-muted">{t("verifyHint")}</p>
      <input type="hidden" name="next" value={next} />
      <Field
        label={t("codeLabel")}
        name="code"
        inputMode="numeric"
        autoComplete="one-time-code"
        maxLength={7}
        required
        autoFocus
        error={state?.fieldErrors?.code}
      />
      <FormMessage state={state} />
      <SubmitButton>{t("verify")}</SubmitButton>
    </form>
  );
}
