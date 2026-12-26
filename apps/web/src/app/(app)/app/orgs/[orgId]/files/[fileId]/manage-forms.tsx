"use client";

import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useActionState, useId, useRef, useState } from "react";
import { FormMessage, SubmitButton, useDraftAction } from "@/components/forms";
import { FILE_ACCEPT, fileError, formatSize } from "@/lib/files";
import { changeFile, deleteFile, refreshFiles } from "../actions";

/** Replaces the file's content with a new version of the same type; name, folder and access stay. */
export function VersionForm({ orgId, fileId, name, maxBytes }: { orgId: string; fileId: string; name: string; maxBytes: number }) {
  const t = useTranslations("files");
  const id = `f${useId()}`;
  const router = useRouter();
  const form = useRef<HTMLFormElement>(null);
  const [working, setWorking] = useState(false);
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);
  const own = name.includes(".") ? `.${name.split(".").pop()?.toLowerCase()}` : FILE_ACCEPT;
  // A new version keeps the name, so it must be the same kind; .jpg and .jpeg are one kind.
  const ext = own === ".jpg" || own === ".jpeg" ? ".jpg,.jpeg" : own;

  async function submit(e: React.SyntheticEvent<HTMLFormElement>) {
    e.preventDefault();
    const file = new FormData(e.currentTarget).get("file");
    if (!(file instanceof File) || file.name === "" || working) return;
    const failed = (code: unknown) => setResult({ ok: false, text: `${file.name}: ${t(`errors.${fileError(code)}`, { max: formatSize(maxBytes) })}` });
    if (file.size > maxBytes) return failed("file_too_large");
    if (file.size === 0) return failed("file_empty");
    setWorking(true);
    setResult(null);
    try {
      const res = await fetch(`/app/orgs/${orgId}/files/${fileId}/version`, {
        method: "PUT",
        body: file,
        headers: { "Content-Type": "application/octet-stream" },
      });
      if (res.ok) {
        setResult({ ok: true, text: t("versionAdded") });
        form.current?.reset();
        await refreshFiles(orgId);
        router.refresh();
      } else {
        failed(((await res.json().catch(() => null)) as { code?: string } | null)?.code);
      }
    } catch {
      failed("unknown");
    } finally {
      setWorking(false);
    }
  }

  return (
    <form ref={form} onSubmit={submit} className="flex flex-col gap-4">
      <p className="text-sm text-text-muted">{t("versionHint", { max: formatSize(maxBytes) })}</p>
      <div className="flex flex-col gap-1.5">
        <label htmlFor={`${id}-file`} className="text-sm font-medium">
          {t("versionChoose")}
        </label>
        <input
          id={`${id}-file`}
          name="file"
          type="file"
          required
          accept={ext}
          className="rounded-xl border border-border-strong bg-bg px-3.5 py-2.5 text-sm transition-colors focus:border-navy"
        />
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="submit"
          disabled={working}
          className="rounded-full bg-navy px-5 py-2 text-sm font-medium text-bg shadow-soft transition-colors hover:bg-navy/90 active:scale-[0.98] disabled:opacity-60"
        >
          {working ? t("versionWorking") : t("versionButton")}
        </button>
        {result ? (
          <span role="status" className={`text-sm break-words ${result.ok ? "text-success" : "text-danger"}`}>
            {result.text}
          </span>
        ) : null}
      </div>
    </form>
  );
}

/** Folder and who may see the file. */
export function ChangeFileForm({ orgId, fileId, folder, restricted }: { orgId: string; fileId: string; folder: string; restricted: boolean }) {
  const t = useTranslations("files");
  const id = `f${useId()}`;
  const { state, formAction, onSubmit, values, version } = useDraftAction(changeFile.bind(null, orgId, fileId), {
    folder,
    restricted: restricted ? "on" : "",
  });
  return (
    <form key={version} action={formAction} onSubmit={onSubmit} className="flex flex-col gap-4">
      <div className="flex max-w-sm flex-col gap-1.5">
        <label htmlFor={`${id}-folder`} className="text-sm font-medium">
          {t("folderOptional")}
        </label>
        <input
          id={`${id}-folder`}
          name="folder"
          maxLength={80}
          defaultValue={values.folder ?? ""}
          className="rounded-xl border border-border-strong bg-bg px-3.5 py-2.5 text-sm transition-colors focus:border-navy"
        />
      </div>
      <label className="flex items-start gap-2 text-sm">
        <input type="checkbox" name="restricted" className="mt-0.5" defaultChecked={values.restricted === "on"} />
        {t("restrictLabel")}
      </label>
      <div className="flex flex-wrap items-center gap-3">
        <SubmitButton>{t("save")}</SubmitButton>
        <FormMessage state={state} />
      </div>
    </form>
  );
}

/** Delete needs a ticked confirmation; the API refuses it without the permission. */
export function DeleteFileForm({ orgId, fileId }: { orgId: string; fileId: string }) {
  const t = useTranslations("files");
  const [state, action, pending] = useActionState(async () => deleteFile(orgId, fileId), undefined);
  const [sure, setSure] = useState(false);
  return (
    <form action={action} className="flex flex-col gap-3">
      <p className="text-sm text-text-muted">{t("deleteHint")}</p>
      <label className="flex items-start gap-2 text-sm">
        <input type="checkbox" className="mt-0.5" checked={sure} onChange={(e) => setSure(e.target.checked)} />
        {t("deleteConfirm")}
      </label>
      <FormMessage state={state} />
      <div>
        <button
          type="submit"
          disabled={!sure || pending}
          className="rounded-md border border-danger px-4 py-2 text-sm font-medium text-danger disabled:opacity-50"
        >
          {t("deleteButton")}
        </button>
      </div>
    </form>
  );
}
