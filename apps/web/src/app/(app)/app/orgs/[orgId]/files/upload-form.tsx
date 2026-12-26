"use client";

import { useTranslations } from "next-intl";
import { useId, useRef, useState } from "react";
import { FILE_ACCEPT, fileError, formatSize } from "@/lib/files";
import { refreshFiles } from "./actions";

const input = "rounded-xl border border-border-strong bg-bg px-3.5 py-2.5 text-sm transition-colors focus:border-navy";
type Result = { name: string; ok: boolean; text: string };

/** Adds one or more files, one after another, and says for each whether it was saved. */
export function UploadForm({ orgId, folders, maxBytes }: { orgId: string; folders: string[]; maxBytes: number }) {
  const t = useTranslations("files");
  const id = `f${useId()}`;
  const form = useRef<HTMLFormElement>(null);
  const [working, setWorking] = useState("");
  const [results, setResults] = useState<Result[]>([]);

  async function send(file: File, folder: string, restricted: boolean): Promise<Result> {
    const failed = (code: unknown) => ({ name: file.name, ok: false, text: t(`errors.${fileError(code)}`, { max: formatSize(maxBytes) }) });
    if (file.size > maxBytes) return failed("file_too_large");
    if (file.size === 0) return failed("file_empty");
    try {
      const res = await fetch(`/app/orgs/${orgId}/files/upload`, {
        method: "POST",
        body: file,
        headers: {
          "Content-Type": "application/octet-stream",
          "X-File-Name": encodeURIComponent(file.name),
          "X-File-Folder": encodeURIComponent(folder),
          "X-File-Restricted": String(restricted),
        },
      });
      if (res.ok) return { name: file.name, ok: true, text: t("added") };
      return failed(((await res.json().catch(() => null)) as { code?: string } | null)?.code);
    } catch {
      return failed("unknown");
    }
  }

  async function submit(e: React.SyntheticEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    const files = data.getAll("files").filter((f): f is File => f instanceof File && f.name !== "");
    if (files.length === 0 || working) return;
    const done: Result[] = [];
    setResults([]);
    for (const [n, file] of files.entries()) {
      setWorking(t("adding", { n: n + 1, total: files.length, name: file.name }));
      done.push(await send(file, String(data.get("folder") ?? ""), data.get("restricted") === "on"));
      setResults([...done]);
    }
    if (done.some((r) => r.ok)) await refreshFiles(orgId);
    if (done.every((r) => r.ok)) form.current?.reset();
    setWorking("");
  }

  return (
    <form ref={form} onSubmit={submit} className="flex flex-col gap-4">
      <div className="flex flex-col gap-1.5">
        <label htmlFor={`${id}-files`} className="text-sm font-medium">
          {t("choose")}
        </label>
        <input id={`${id}-files`} name="files" type="file" multiple required accept={FILE_ACCEPT} aria-describedby={`${id}-hint`} className={input} />
        <span id={`${id}-hint`} className="text-xs text-text-muted">
          {t("chooseHint", { max: formatSize(maxBytes) })}
        </span>
      </div>
      <div className="flex max-w-sm flex-col gap-1.5">
        <label htmlFor={`${id}-folder`} className="text-sm font-medium">
          {t("folderOptional")}
        </label>
        <input id={`${id}-folder`} name="folder" maxLength={80} list={`${id}-folders`} className={input} />
        <datalist id={`${id}-folders`}>
          {folders.map((f) => (
            <option key={f} value={f} />
          ))}
        </datalist>
      </div>
      <label className="flex items-start gap-2 text-sm">
        <input type="checkbox" name="restricted" className="mt-0.5" />
        {t("restrictLabel")}
      </label>
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="submit"
          disabled={working !== ""}
          className="rounded-full bg-navy px-5 py-2 text-sm font-medium text-bg shadow-soft transition-colors hover:bg-navy/90 active:scale-[0.98] disabled:opacity-60"
        >
          {t("add")}
        </button>
        <span role="status" className="text-sm break-words text-text-muted">
          {working}
        </span>
      </div>
      {results.length > 0 ? (
        <ul aria-live="polite" aria-label={t("results")} className="flex flex-col gap-1 text-sm">
          {results.map((r, n) => (
            <li key={n} className={`break-words ${r.ok ? "text-success" : "text-danger"}`}>
              {r.name}: {r.text}
            </li>
          ))}
        </ul>
      ) : null}
    </form>
  );
}
