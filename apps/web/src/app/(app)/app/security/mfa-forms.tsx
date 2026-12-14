"use client";

import { useTranslations } from "next-intl";
import { useActionState, useState } from "react";
import { Field, FormMessage, SubmitButton } from "@/components/forms";
import { type EnrolState, confirmMfaEnrolment, createRecoveryCodes, disableMfa, startMfaEnrolment } from "./actions";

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

function ShowCodes({ codes }: { codes: string[] }) {
  const t = useTranslations("mfa");
  const [copied, setCopied] = useState(false);
  const text = codes.join("\n");
  const download = `data:text/plain;charset=utf-8,${encodeURIComponent(`Connect2Consult recovery codes\n\n${text}\n`)}`;
  return (
    <div className="flex flex-col gap-3">
      <p role="alert" className="text-sm font-medium text-accent">
        {t("codesShownOnce")}
      </p>
      <ol aria-label={t("codesListLabel")} className="grid max-w-md grid-cols-2 gap-x-6 gap-y-1 font-mono text-sm">
        {codes.map((c) => (
          <li key={c}>{c}</li>
        ))}
      </ol>
      <div className="flex flex-wrap gap-3 text-sm">
        <button
          type="button"
          className="rounded-md border border-border px-3 py-1.5 hover:bg-surface-muted"
          onClick={() => navigator.clipboard.writeText(text).then(() => setCopied(true))}
        >
          {copied ? t("codesCopied") : t("codesCopy")}
        </button>
        <a
          href={download}
          download="connect2consult-recovery-codes.txt"
          className="rounded-md border border-border px-3 py-1.5 hover:bg-surface-muted"
        >
          {t("codesDownload")}
        </a>
      </div>
    </div>
  );
}

export function RecoveryCodes({ remaining }: { remaining: number }) {
  const [state, action] = useActionState(createRecoveryCodes, undefined);
  const t = useTranslations("mfa");
  if (state?.codes) return <ShowCodes codes={state.codes} />;
  return (
    <form action={action} className="flex flex-col gap-3">
      <p className={`text-sm ${remaining === 0 ? "font-medium text-accent" : "text-text-muted"}`}>
        {t("codesRemaining", { count: remaining })} {remaining === 0 ? t("codesNone") : null}
      </p>
      <FormMessage state={state?.error ? { error: state.error } : undefined} />
      <div>
        <SubmitButton>{remaining === 0 ? t("codesCreate") : t("codesReplace")}</SubmitButton>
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
