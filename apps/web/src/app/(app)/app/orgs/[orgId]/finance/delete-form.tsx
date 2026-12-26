"use client";

import { useTranslations } from "next-intl";
import { useActionState, useState } from "react";
import { FormMessage } from "@/components/forms";
import { deleteFinanceRecord } from "./actions";

/** Delete needs a ticked confirmation; the API refuses it without finance.records.write. */
export function DeleteFinanceRecordForm({ orgId, recordId }: { orgId: string; recordId: string }) {
  const [state, action, pending] = useActionState(deleteFinanceRecord.bind(null, orgId, recordId), undefined);
  const [sure, setSure] = useState(false);
  const t = useTranslations("finance");
  return (
    <form action={action} className="flex flex-col gap-3">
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
