"use client";

import { useTranslations } from "next-intl";
import { useId } from "react";
import { useFormStatus } from "react-dom";

export type FormState = { error?: string; message?: string; fieldErrors?: Record<string, string> } | undefined;

export function SubmitButton({ children, pendingText }: { children: React.ReactNode; pendingText?: string }) {
  const { pending } = useFormStatus();
  const t = useTranslations("common");
  return (
    <button
      type="submit"
      disabled={pending}
      className="rounded-md bg-accent px-4 py-2 text-sm font-medium text-accent-contrast disabled:opacity-60"
    >
      {pending ? (pendingText ?? t("working")) : children}
    </button>
  );
}

export function FormMessage({ state }: { state: FormState }) {
  if (!state?.error && !state?.message) return null;
  return (
    <p role={state.error ? "alert" : "status"} className={`text-sm ${state.error ? "text-danger" : "text-success"}`}>
      {state.error ?? state.message}
    </p>
  );
}

export function Field({
  label,
  name,
  type = "text",
  error,
  ...rest
}: { label: string; name: string; type?: string; error?: string } & React.InputHTMLAttributes<HTMLInputElement>) {
  // Unique per form: Next.js keeps the previous page mounted (hidden), and a repeated id would tie
  // this label to another page's input.
  const id = `f${useId()}-${name}`;
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      <input
        id={id}
        name={name}
        type={type}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${id}-err` : undefined}
        className="rounded-md border border-border bg-surface px-3 py-2 text-sm"
        {...rest}
      />
      {error ? (
        <span id={`${id}-err`} className="text-xs text-danger">
          {error}
        </span>
      ) : null}
    </div>
  );
}
