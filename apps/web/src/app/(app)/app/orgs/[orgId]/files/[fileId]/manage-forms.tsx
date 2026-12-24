"use client";

import { useTranslations } from "next-intl";
import { useActionState, useId, useState } from "react";
import { FormMessage, SubmitButton, useDraftAction } from "@/components/forms";
import { changeFile, deleteFile } from "../actions";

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
