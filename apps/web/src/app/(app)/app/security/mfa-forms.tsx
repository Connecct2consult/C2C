"use client";

import { useTranslations } from "next-intl";
import { useActionState } from "react";
import { Field, FormMessage, SubmitButton } from "@/components/forms";
import { type EnrolState, confirmMfaEnrolment, disableMfa, startMfaEnrolment } from "./actions";

function ConfirmStep({ start }: { start: NonNullable<EnrolState> }) {
  const [state, action] = useActionState(confirmMfaEnrolment.bind(null, start.factorId ?? ""), start);
  const t = useTranslations("mfa");
  if (state?.message) return <FormMessage state={state} />;
  return (
    <form action={action} className="flex flex-col gap-4 sm:max-w-md" noValidate>
      <ol className="flex list-decimal flex-col gap-3 ps-5 text-sm">
        <li>
          {t("scanStep")}
          {/* Supabase returns the QR code as an SVG data URL. */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={start.qr} alt={t("qrAlt")} width={180} height={180} className="mt-2 rounded-md bg-white p-2" />
          <p className="mt-2 text-text-muted">{t("manualKey")}</p>
          <code aria-label={t("manualKeyLabel")} className="block break-all rounded bg-surface-muted px-2 py-1 font-mono text-xs">
            {start.secret}
          </code>
        </li>
        <li>{t("enterStep")}</li>
      </ol>
      <Field
        label={t("codeLabel")}
        name="code"
        inputMode="numeric"
        autoComplete="one-time-code"
        maxLength={7}
        required
        error={state?.fieldErrors?.code}
      />
      <FormMessage state={state?.error ? { error: state.error } : undefined} />
      <div>
        <SubmitButton>{t("confirm")}</SubmitButton>
      </div>
    </form>
  );
}

export function EnrolMfa() {
  const [start, action] = useActionState(startMfaEnrolment, undefined);
  const t = useTranslations("mfa");
  if (start?.factorId) return <ConfirmStep key={start.factorId} start={start} />;
  return (
    <form action={action} className="flex flex-col gap-3">
      <FormMessage state={start} />
      <div>
        <SubmitButton>{t("setUp")}</SubmitButton>
      </div>
    </form>
  );
}

export function DisableMfa({ factorId }: { factorId: string }) {
  const [state, action] = useActionState(disableMfa.bind(null, factorId), undefined);
  const t = useTranslations("mfa");
  return (
    <form action={action} className="flex flex-col gap-4 sm:max-w-md" noValidate>
      <p className="text-sm text-text-muted">{t("turnOffHint")}</p>
      <Field
        label={t("codeLabel")}
        name="code"
        inputMode="numeric"
        autoComplete="one-time-code"
        maxLength={7}
        required
        error={state?.fieldErrors?.code}
      />
      <FormMessage state={state} />
      <div>
        <SubmitButton>{t("turnOff")}</SubmitButton>
      </div>
    </form>
  );
}
