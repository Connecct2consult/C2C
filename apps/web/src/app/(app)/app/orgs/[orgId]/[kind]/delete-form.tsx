"use client";

import { useTranslations } from "next-intl";
import { useActionState, useState } from "react";
import { FormMessage } from "@/components/forms";
import { deleteRecord } from "./actions";

/** Delete needs a ticked confirmation; the API refuses it without the delete permission. */
export function DeleteRecordForm({
  orgId,
  kind,
  recordId,
  confirmText,
}: {
  orgId: string;
  kind: string;
  recordId: string;
  confirmText: string;
}) {
  const [state, action, pending] = useActionState(deleteRecord.bind(null, orgId, kind, recordId), undefined);
  const [sure, setSure] = useState(false);
  const t = useTranslations("business.ui");
  return (
    <form action={action} className="flex flex-col gap-3">
      <p className="text-sm text-text-muted">{t("deleteHint")}</p>
      <label className="flex items-start gap-2 text-sm">
        <input type="checkbox" className="mt-0.5" checked={sure} onChange={(e) => setSure(e.target.checked)} />
        {confirmText}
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
