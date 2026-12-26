"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";
import { type KeyboardEvent, useId, useRef, useState } from "react";
import { FormMessage, SubmitButton, useDraftAction } from "@/components/forms";
import { ATTACH_MAX, type Attachable, REQUEST_MAX, REQUEST_MIN } from "@/lib/tasks";
import { createTask, followUpTask } from "./actions";

/** Where a person writes what they need. The text is kept if sending fails. With `follows`, it
 *  asks a follow-up on that finished request (same conversation). With `files`, up to ATTACH_MAX
 *  company files can be attached for the AI team to read (E6-2). */
export function AskForm({
  orgId,
  initial = "",
  follows,
  files = [],
  listLimit,
}: {
  orgId: string;
  initial?: string;
  follows?: string;
  files?: Attachable[];
  /** Set when only the newest files could be listed. */
  listLimit?: number;
}) {
  const t = useTranslations("command");
  const action = follows ? followUpTask.bind(null, orgId, follows) : createTask.bind(null, orgId);
  const { state, formAction, onSubmit, values, version } = useDraftAction(action, {
    request: initial,
  });
  const id = `f${useId()}-request`;
  const [length, setLength] = useState((values.request ?? "").length);
  // Kept outside the form, so the choice survives a refused send (the form is rebuilt then).
  const [picked, setChosen] = useState<string[]>([]);
  // A chosen file that has left the list (deleted, or no longer visible) is neither shown nor sent.
  const chosen = picked.filter((fileId) => files.some((f) => f.id === fileId));
  const error = state?.fieldErrors?.request;

  return (
    <form key={version} action={formAction} onSubmit={onSubmit} className="flex flex-col gap-3">
      <label htmlFor={id} className="text-sm font-medium">
        {follows ? t("followUpLabel") : t("askLabel")}
      </label>
      <textarea
        id={id}
        name="request"
        rows={follows ? 3 : 5}
        autoFocus={Boolean(initial)}
        required
        minLength={REQUEST_MIN}
        maxLength={REQUEST_MAX}
        defaultValue={values.request ?? ""}
        onChange={(e) => setLength(e.target.value.length)}
        placeholder={follows ? t("followUpPlaceholder") : t("askPlaceholder")}
        aria-invalid={error ? true : undefined}
        aria-describedby={`${id}-hint${error ? ` ${id}-err` : ""}`}
        className="rounded-xl border border-border-strong bg-bg px-3.5 py-2.5 text-sm transition-colors focus:border-navy"
      />
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-text-muted">
        <span id={`${id}-hint`}>{t("askHint")}</span>
        <span aria-live="polite">{t("count", { n: length, max: REQUEST_MAX })}</span>
      </div>
      {error ? (
        <span id={`${id}-err`} className="text-xs text-danger">
          {error}
        </span>
      ) : null}
      {files.length ? (
        <AttachPicker orgId={orgId} files={files} chosen={chosen} setChosen={setChosen} listLimit={listLimit} />
      ) : null}
      {chosen.map((fileId) => (
        <input key={fileId} type="hidden" name="attachment" value={fileId} />
      ))}
      <FormMessage state={state} />
      <div>
        <SubmitButton pendingText={t("sending")}>{t("send")}</SubmitButton>
      </div>
    </form>
  );
}

/** Choosing company files to attach: a list to tick, with a name filter. Chosen files show as
 *  chips that can be removed. Adding a new file happens on the Files page (scanning, limits). */
/** Enter in the file filter or on a checkbox must not send the request (implicit form submission). */
const keepEnter = (e: KeyboardEvent<HTMLInputElement>) => {
  if (e.key === "Enter") e.preventDefault();
};

function AttachPicker({
  orgId,
  files,
  chosen,
  setChosen,
  listLimit,
}: {
  orgId: string;
  files: Attachable[];
  chosen: string[];
  setChosen: (ids: string[]) => void;
  listLimit?: number;
}) {
  const t = useTranslations("command.attach");
  const id = `a${useId()}`;
  const [filter, setFilter] = useState("");
  const summary = useRef<HTMLElement>(null);
  const byId = new Map(files.map((f) => [f.id, f]));
  const needle = filter.trim().toLowerCase();
  const shown = needle ? files.filter((f) => f.name.toLowerCase().includes(needle)) : files;
  const full = chosen.length >= ATTACH_MAX;
  const toggle = (fileId: string, on: boolean) =>
    setChosen(on ? [...chosen, fileId].slice(0, ATTACH_MAX) : chosen.filter((c) => c !== fileId));

  return (
    <div className="flex flex-col gap-2">
      {chosen.length ? (
        <ul aria-label={t("title")} className="flex flex-wrap gap-2">
          {chosen.map((fileId) => {
            const name = byId.get(fileId)?.name ?? fileId;
            return (
              <li key={fileId} className="flex items-center gap-1 rounded-full border border-border bg-surface px-3 py-1 text-xs">
                <span className="max-w-[16rem] truncate">{name}</span>
                <button
                  type="button"
                  onClick={(e) => {
                    // Keep the keyboard's place: the next chip's button, else the list's heading.
                    const li = e.currentTarget.closest("li");
                    const next = (li?.nextElementSibling ?? li?.previousElementSibling)?.querySelector("button");
                    toggle(fileId, false);
                    (next ?? summary.current)?.focus();
                  }}
                  aria-label={t("remove", { name })}
                  className="inline-flex min-h-6 min-w-6 items-center justify-center rounded-full text-text-muted hover:text-danger"
                >
                  ×
                </button>
              </li>
            );
          })}
        </ul>
      ) : null}
      <details className="rounded-xl border border-border bg-surface/60 text-sm">
        <summary ref={summary} className="cursor-pointer px-3.5 py-2 font-medium">
          {t("summary")}
          <span className="ml-2 text-xs font-normal text-text-muted" aria-live="polite">
            {t("chosen", { n: chosen.length, max: ATTACH_MAX })}
          </span>
        </summary>
        <div className="flex flex-col gap-2 border-t border-border px-3.5 py-3">
          <p className="text-xs text-text-muted">{t("hint", { max: ATTACH_MAX })}</p>
          <label htmlFor={`${id}-find`} className="sr-only">
            {t("search")}
          </label>
          <input
            id={`${id}-find`}
            type="search"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            onKeyDown={keepEnter}
            placeholder={t("search")}
            className="rounded-lg border border-border-strong bg-bg px-3 py-1.5 text-sm focus:border-navy"
          />
          {shown.length ? (
            <ul className="flex max-h-56 flex-col gap-1 overflow-y-auto">
              {shown.map((f) => {
                const on = chosen.includes(f.id);
                return (
                  <li key={f.id}>
                    <label
                      className={`flex items-center gap-2 rounded-md px-2 py-1 ${on || !full ? "hover:bg-surface-muted" : "opacity-50"}`}
                    >
                      <input
                        type="checkbox"
                        checked={on}
                        disabled={!on && full}
                        onChange={(e) => toggle(f.id, e.target.checked)}
                        onKeyDown={keepEnter}
                      />
                      <span className="min-w-0 truncate">{f.name}</span>
                      {f.folder ? <span className="shrink-0 text-xs text-text-muted">{f.folder}</span> : null}
                    </label>
                  </li>
                );
              })}
            </ul>
          ) : (
            <p className="text-xs text-text-muted">{t("none")}</p>
          )}
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-text-muted">
            {listLimit ? <span>{t("limit", { n: listLimit })}</span> : <span />}
            <Link href={`/app/orgs/${orgId}/files`} className="underline-offset-2 hover:underline">
              {t("addNew")}
            </Link>
          </div>
        </div>
      </details>
    </div>
  );
}
