"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";
import { useActionState, useEffect, useId, useRef, useState } from "react";
import { useFormStatus } from "react-dom";
import { submitEnquiry, type EnquiryState } from "@/app/(public)/enquiry-actions";
import { ENQUIRY_TOPICS } from "@/lib/site/config";
import { staticEnquirySubmitter } from "@/lib/site/enquiry-static";
import { isStaticSite } from "@/lib/site/static-site";
import type { EnquiryKind } from "@/lib/site/enquiry";
import { Icon } from "./icons";
import { buttonClass } from "./ui";

const inputClass =
  "w-full rounded-xl border border-border-strong bg-bg px-4 py-3 text-[0.95rem] text-text transition-[border-color,box-shadow] duration-200 placeholder:text-text-muted/70 hover:border-navy/30 focus:border-accent focus:ring-4 focus:ring-accent/15 focus:outline-none aria-[invalid=true]:border-danger aria-[invalid=true]:ring-danger/10";

function FieldShell({
  id,
  label,
  hint,
  error,
  required,
  requiredLabel,
  children,
  className = "",
}: {
  id: string;
  label: string;
  hint?: string;
  error?: string;
  required?: boolean;
  requiredLabel: string;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={`flex flex-col gap-2 ${className}`}>
      <label htmlFor={id} className="flex items-baseline justify-between gap-3 text-sm font-medium text-navy">
        <span>
          {label}
          {required ? (
            <span className="text-accent" aria-hidden>
              {" "}*
            </span>
          ) : null}
          {required ? <span className="sr-only"> ({requiredLabel})</span> : null}
        </span>
        {hint && !required ? <span className="text-xs font-normal text-text-muted">{hint}</span> : null}
      </label>
      {children}
      {error ? (
        <p id={`${id}-err`} className="flex items-center gap-1.5 text-sm text-danger">
          <Icon name="close" className="size-3.5" strokeWidth={2.2} />
          {error}
        </p>
      ) : hint && required ? (
        <p className="text-xs text-text-muted">{hint}</p>
      ) : null}
    </div>
  );
}

function Submit({ label, pending: pendingLabel }: { label: string; pending: string }) {
  const { pending } = useFormStatus();
  return (
    <button type="submit" disabled={pending} className={`${buttonClass("primary", "lg")} w-full disabled:cursor-wait disabled:opacity-70 sm:w-auto`}>
      {pending ? (
        <>
          <span className="size-4 animate-spin rounded-full border-2 border-current border-t-transparent" aria-hidden />
          {pendingLabel}
        </>
      ) : (
        <>
          {label}
          <Icon name="arrowRight" className="size-4 transition-transform duration-200 group-hover:translate-x-0.5" />
        </>
      )}
    </button>
  );
}

export function EnquiryForm({ kind }: { kind: EnquiryKind }) {
  const t = useTranslations("site.form");
  // GitHub Pages build: no server, so the browser sends the form to Web3Forms (lib/site/static-site.ts).
  const submit = isStaticSite() ? staticEnquirySubmitter(t as unknown as (key: string) => string) : submitEnquiry;
  const [state, action] = useActionState<EnquiryState, FormData>(submit, undefined);
  const uid = useId();
  const id = (name: string) => `${uid}-${name}`;
  const successRef = useRef<HTMLDivElement>(null);
  const errorRef = useRef<HTMLParagraphElement>(null);
  // Fields the visitor has changed since the last attempt: their error message is hidden again.
  const [edited, setEdited] = useState<{ for: EnquiryState; names: Set<string> }>({ for: state, names: new Set() });
  if (edited.for !== state) setEdited({ for: state, names: new Set() });
  const markEdited = (name: string) => {
    if (!name || edited.names.has(name)) return;
    setEdited({ for: state, names: new Set(edited.names).add(name) });
  };
  const fe = Object.fromEntries(
    Object.entries(state?.fieldErrors ?? {}).filter(([name]) => !edited.names.has(name)),
  ) as Record<string, string>;
  const v = state?.values ?? {};
  const booking = kind === "consultation";

  useEffect(() => {
    if (state?.status === "sent") successRef.current?.focus();
    else if (state?.status === "error") errorRef.current?.focus();
  }, [state]);

  if (state?.status === "sent") {
    return (
      <div ref={successRef} tabIndex={-1} role="status" className="flex flex-col items-start gap-5 py-6 focus:outline-none">
        <span className="inline-grid size-14 place-items-center rounded-full bg-success/10 text-success">
          <Icon name="check" className="size-7" strokeWidth={2} />
        </span>
        <h3 className="font-display text-3xl text-navy">{booking ? t("bookedTitle") : t("sentTitle")}</h3>
        <p className="max-w-md leading-relaxed text-text-muted">
          {booking ? t("bookedBody", { email: state.email ?? "" }) : t("sentBody", { email: state.email ?? "" })}
        </p>
        <Link href="/" className={buttonClass("secondary")}>
          <Icon name="arrowRight" className="size-4 rotate-180" />
          {t("backHome")}
        </Link>
      </div>
    );
  }

  const aria = (name: string) => ({
    id: id(name),
    name,
    "aria-invalid": fe[name] ? true : undefined,
    "aria-describedby": fe[name] ? `${id(name)}-err` : undefined,
    defaultValue: v[name],
  });

  return (
    <form
      action={action}
      noValidate
      className="grid gap-6"
      onChange={(e) => {
        const target = e.target as unknown as { name?: string };
        markEdited(target.name ?? "");
      }}
    >
      <input type="hidden" name="kind" value={kind} />
      {/* Spam trap, hidden from people and assistive technology. */}
      <div aria-hidden className="absolute -left-[9999px] h-px w-px overflow-hidden">
        <label htmlFor={id("website")}>{t("honeypot")}</label>
        <input id={id("website")} name="website" type="text" tabIndex={-1} autoComplete="off" />
      </div>

      {state?.status === "error" && state.error ? (
        <p ref={errorRef} tabIndex={-1} role="alert" className="flex items-start gap-2.5 rounded-xl border border-danger/30 bg-danger/5 px-4 py-3 text-sm text-danger focus:outline-none">
          <Icon name="close" className="mt-0.5 size-4" strokeWidth={2} />
          {state.error}
        </p>
      ) : null}

      <div className="grid gap-6 sm:grid-cols-2">
        <FieldShell id={id("name")} label={t("name")} error={fe.name} required requiredLabel={t("required")}>
          <input {...aria("name")} type="text" autoComplete="name" required maxLength={120} className={inputClass} />
        </FieldShell>
        <FieldShell id={id("email")} label={t("email")} error={fe.email} required requiredLabel={t("required")}>
          <input {...aria("email")} type="email" autoComplete="email" inputMode="email" required maxLength={254} className={inputClass} />
        </FieldShell>
        <FieldShell id={id("company")} label={t("company")} hint={t("companyHint")} error={fe.company} requiredLabel={t("required")}>
          <input {...aria("company")} type="text" autoComplete="organization" maxLength={160} className={inputClass} />
        </FieldShell>
        <FieldShell id={id("phone")} label={t("phone")} hint={t("phoneHint")} error={fe.phone} requiredLabel={t("required")}>
          <input {...aria("phone")} type="tel" autoComplete="tel" inputMode="tel" maxLength={40} className={inputClass} />
        </FieldShell>
      </div>

      <FieldShell id={id("topic")} label={t("topic")} error={fe.topic} required requiredLabel={t("required")}>
        <div className="relative">
          <select key={v.topic ?? "none"} {...aria("topic")} defaultValue={v.topic ?? ""} required className={`${inputClass} appearance-none pe-11`}>
            <option value="" disabled>
              {t("topicPlaceholder")}
            </option>
            {ENQUIRY_TOPICS.map((topic) => (
              <option key={topic} value={topic}>
                {t(`topics.${topic}`)}
              </option>
            ))}
          </select>
          <Icon name="chevronDown" className="pointer-events-none absolute top-1/2 right-4 size-4 -translate-y-1/2 text-text-muted" />
        </div>
      </FieldShell>

      {booking ? (
        <div className="grid gap-6 sm:grid-cols-2">
          <FieldShell id={id("preferredTimes")} label={t("preferredTimes")} hint={t("preferredTimesHint")} error={fe.preferredTimes} requiredLabel={t("required")}>
            <input {...aria("preferredTimes")} type="text" maxLength={300} placeholder={t("preferredTimesHint")} className={inputClass} />
          </FieldShell>
          <FieldShell id={id("timezone")} label={t("timezone")} hint={t("timezoneHint")} error={fe.timezone} requiredLabel={t("required")}>
            <input {...aria("timezone")} type="text" maxLength={80} placeholder={t("timezoneHint")} className={inputClass} />
          </FieldShell>
        </div>
      ) : null}

      <FieldShell
        id={id("message")}
        label={t("message")}
        hint={t("messageHint")}
        error={fe.message}
        required={!booking}
        requiredLabel={t("required")}
      >
        <textarea {...aria("message")} rows={booking ? 4 : 6} maxLength={4000} required={!booking} className={`${inputClass} resize-y`} />
      </FieldShell>

      <div className="flex flex-col gap-2">
        <label htmlFor={id("consent")} className="flex cursor-pointer items-start gap-3 text-sm leading-relaxed text-text-muted">
          <input
            id={id("consent")}
            name="consent"
            type="checkbox"
            required
            defaultChecked={v.consent === "on"}
            aria-invalid={fe.consent ? true : undefined}
            aria-describedby={fe.consent ? `${id("consent")}-err` : undefined}
            className="mt-0.5 size-4.5 shrink-0 cursor-pointer rounded accent-[var(--c2c-accent)]"
          />
          <span>
            {t.rich("consent", {
              link: (chunks) => (
                <Link href="/privacy" className="font-medium text-accent underline underline-offset-4 hover:text-accent-hover">
                  {chunks}
                </Link>
              ),
            })}
          </span>
        </label>
        {fe.consent ? (
          <p id={`${id("consent")}-err`} className="ms-7.5 text-sm text-danger">
            {fe.consent}
          </p>
        ) : null}
      </div>

      <div className="flex flex-col gap-4 border-t border-border pt-6 sm:flex-row sm:items-center sm:justify-between">
        <Submit label={booking ? t("requestConsultation") : t("sendMessage")} pending={t("sending")} />
      </div>
    </form>
  );
}
