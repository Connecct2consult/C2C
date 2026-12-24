"use client";

import { useEffect } from "react";
import { sendClientReport, toClientReport } from "@/lib/client-error";

/** Reports errors that no error page catches (for example in a click handler or a timer).
 *  Only scripts from our own site: errors from browser extensions are left out. */
export function ErrorListener() {
  useEffect(() => {
    const onError = (e: ErrorEvent) => {
      if (e.filename && !e.filename.startsWith(window.location.origin)) return;
      sendClientReport(toClientReport(e.error ?? e.message, window.location.pathname, "window"));
    };
    const onRejection = (e: PromiseRejectionEvent) => {
      sendClientReport(toClientReport(e.reason, window.location.pathname, "promise"));
    };
    window.addEventListener("error", onError);
    window.addEventListener("unhandledrejection", onRejection);
    return () => {
      window.removeEventListener("error", onError);
      window.removeEventListener("unhandledrejection", onRejection);
    };
  }, []);
  return null;
}
