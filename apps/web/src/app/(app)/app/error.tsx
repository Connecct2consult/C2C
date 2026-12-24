"use client";

import { useTranslations } from "next-intl";
import { useEffect } from "react";
import { sendClientReport, toClientReport } from "@/lib/client-error";

/** A page inside the signed-in app failed. The sidebar stays; the error is reported (server
 *  errors were reported on the server already, see toClientReport). */
export default function AppError({ error, retry }: { error: unknown; retry: () => void }) {
  const t = useTranslations("app");
  useEffect(() => {
    sendClientReport(toClientReport(error, window.location.pathname, "boundary"));
  }, [error]);
  return (
    <div role="alert" className="flex flex-col items-start gap-3 py-10">
      <h1 className="font-display text-3xl text-navy">{t("errorTitle")}</h1>
      <p className="max-w-xl text-text-muted">{t("errorBody")}</p>
      <button
        type="button"
        onClick={() => retry()}
        className="mt-2 rounded-xl bg-navy px-4 py-2 text-sm font-medium text-bg transition-colors hover:bg-navy/90"
      >
        {t("errorRetry")}
      </button>
    </div>
  );
}
