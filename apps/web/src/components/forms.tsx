"use client";

import { useTranslations } from "next-intl";
import { useActionState, useId, useState } from "react";
import { useFormStatus } from "react-dom";

export type FormState = { error?: string; message?: string; fieldErrors?: Record<string, string> } | undefined;

export type Draft = Record<string, string | null | undefined>;

/** useActionState for forms whose inputs use defaultValue. React clears such a form after every
 *  submit, so when the save fails the person would lose what they typed. The values are copied as
 *  the form is sent (onSubmit) and, after a failed save, become the inputs' defaults again; after a
 *  successful one the form shows `initial`. The server action is passed through untouched, so its
 *  redirects work as usual. Give the <form> key={version} and onSubmit={onSubmit}. */
export function useDraftAction(
  action: (prev: FormState, formData: FormData) => Promise<FormState>,
  initial: Draft,
): { state: FormState; formAction: (formData: FormData) => void; onSubmit: React.FormEventHandler<HTMLFormElement>; values: Draft; version: number } {
  const [state, formAction] = useActionState(action, undefined);
  const [draft, setDraft] = useState<Draft>(initial);
  // A new result rebuilds the form (React's "adjust state while rendering" pattern).
  const [seen, setSeen] = useState<FormState>(state);
  const [version, setVersion] = useState(0);
  if (state !== seen) {
    setSeen(state);
    setVersion(version + 1);
  }
  const onSubmit: React.FormEventHandler<HTMLFormElement> = (e) => {
    const data = new FormData(e.currentTarget);
    setDraft(Object.fromEntries([...data.entries()].filter(([k]) => !k.startsWith("$")).map(([k, v]) => [k, String(v)])));
  };
  const failed = Boolean(state?.error || state?.fieldErrors);
  return { state, formAction, onSubmit, values: failed ? draft : initial, version };
}

export function SubmitButton({ children, pendingText }: { children: React.ReactNode; pendingText?: string }) {
  const { pending } = useFormStatus();
  const t = useTranslations("common");
  return (
    <button
      type="submit"
      disabled={pending}
      className="rounded-full bg-navy px-5 py-2 text-sm font-medium text-bg shadow-soft transition-colors hover:bg-navy/90 active:scale-[0.98] disabled:opacity-60"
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
        className="rounded-xl border border-border-strong bg-bg px-3.5 py-2.5 text-sm transition-colors focus:border-navy"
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
