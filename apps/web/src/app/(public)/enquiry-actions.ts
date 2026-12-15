"use server";

import { getTranslations } from "next-intl/server";
import { apiBaseUrl } from "@/lib/env";
import { isPreviewMode } from "@/lib/preview";
import { ENQUIRY_FIELDS, apiEnquiryFieldErrors, enquiryFieldErrors, enquirySchema } from "@/lib/site/enquiry";

export type EnquiryState =
  | {
      status: "idle" | "error" | "sent";
      error?: string;
      fieldErrors?: Record<string, string>;
      values?: Record<string, string>;
      email?: string;
    }
  | undefined;

/** Validates a contact or booking form and stores it through the API (POST /v1/public/enquiries).
 *  No sign-in needed; the API rate-limits and validates again. */
export async function submitEnquiry(_prev: EnquiryState, formData: FormData): Promise<EnquiryState> {
  const t = await getTranslations("site.form");
  const values: Record<string, string> = {};
  for (const key of ENQUIRY_FIELDS) {
    const v = formData.get(key);
    if (typeof v === "string") values[key] = v;
  }

  // Spam trap: real people never see or fill this field. Pretend success, store nothing.
  if (String(formData.get("website") ?? "").trim() !== "") return { status: "sent", email: values.email };

  const parsed = enquirySchema.safeParse({ ...values, kind: formData.get("kind") });
  if (!parsed.success) {
    const codes = enquiryFieldErrors(parsed.error);
    const fieldErrors = Object.fromEntries(Object.entries(codes).map(([k, code]) => [k, t(`validation.${code}`)]));
    return { status: "error", error: t("errorFields"), fieldErrors, values };
  }
  const data = parsed.data;

  // Review preview: forms are not connected yet, so say so plainly and keep what was typed.
  if (isPreviewMode()) return { status: "error", error: t("previewNotice"), values };

  try {
    const res = await fetch(`${apiBaseUrl()}/v1/public/enquiries`, {
      method: "POST",
      cache: "no-store",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        kind: data.kind,
        name: data.name,
        email: data.email,
        company: data.company ?? null,
        phone: data.phone ?? null,
        topic: data.topic,
        message: data.message ?? null,
        preferred_times: data.preferredTimes ?? null,
        timezone: data.timezone ?? null,
        consent: true,
      }),
    });
    if (res.status === 429) return { status: "error", error: t("errorRateLimited"), values };
    if (res.status === 422) {
      // The API rejected specific fields (e.g. an email domain its stricter check refuses):
      // point at those fields instead of asking the visitor to "try again".
      const codes = apiEnquiryFieldErrors(await res.json().catch(() => null));
      if (Object.keys(codes).length > 0) {
        const fieldErrors = Object.fromEntries(Object.entries(codes).map(([k, code]) => [k, t(`validation.${code}`)]));
        return { status: "error", error: t("errorFields"), fieldErrors, values };
      }
    }
    if (!res.ok) return { status: "error", error: t("errorGeneric"), values };
  } catch {
    return { status: "error", error: t("errorGeneric"), values };
  }
  return { status: "sent", email: data.email };
}
