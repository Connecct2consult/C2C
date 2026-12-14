"use client";

import { useTranslations } from "next-intl";
import { useActionState } from "react";
import { Field, FormMessage, SubmitButton } from "@/components/forms";
import { recoverWithCode, verifyMfaLogin } from "../../actions";

/** Lost phone: one of the saved recovery codes instead of the app's 6-digit code. */
export function RecoveryForm() {
  const [state, action] = useActionState(recoverWithCode, undefined);
  const t = useTranslations("mfa");
  return (
    <details className="rounded-md border border-border px-4 py-3 text-sm" open={Boolean(state)}>
      <summary className="cursor-pointer text-accent">{t("lostPhone")}</summary>
      <form action={action} className="mt-3 flex flex-col gap-3" noValidate>
        <p className="text-text-muted">{t("recoverHint")}</p>
        <Field
          label={t("recoveryCodeLabel")}
          name="recoveryCode"
          autoComplete="off"
          autoCapitalize="characters"
          spellCheck={false}
          maxLength={40}
          required
          error={state?.fieldErrors?.recoveryCode}
        />
        <FormMessage state={state} />
        <div>
          <SubmitButton>{t("recoverButton")}</SubmitButton>
        </div>
        <p className="text-text-muted">{t("noCodesHelp")}</p>
      </form>
    </details>
  );
}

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
