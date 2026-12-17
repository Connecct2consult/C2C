import { ENQUIRY_FIELDS, enquiryFieldErrors, enquirySchema, type EnquiryInput, type EnquiryState } from "./enquiry";
import { WEB3FORMS_ENDPOINT, web3formsKey } from "./static-site";

/** Enquiry form on the GitHub Pages build (see static-site.ts): no server, so the browser validates
 *  with the same rules as the server action and sends the enquiry to Web3Forms, which emails it to
 *  the founder. Same result shape as submitEnquiry, so the form renders it the same way. */

type Translate = (key: string) => string;

/** JSON body for https://api.web3forms.com/submit. Field labels are plain English: this is an
 *  email to the founder, not page text. */
export function web3formsBody(data: EnquiryInput, accessKey: string, topicLabel: string): Record<string, string> {
  const booking = data.kind === "consultation";
  const body: Record<string, string> = {
    access_key: accessKey,
    subject: `${booking ? "Consultation request" : "Website enquiry"}: ${topicLabel} (${data.name})`,
    from_name: "Connect2Consult website",
    name: data.name,
    email: data.email,
    type: booking ? "Consultation request" : "Contact enquiry",
    topic: topicLabel,
  };
  if (data.company) body.company = data.company;
  if (data.phone) body.phone = data.phone;
  if (data.preferredTimes) body["preferred times"] = data.preferredTimes;
  if (data.timezone) body.timezone = data.timezone;
  if (data.message) body.message = data.message;
  body.consent = "Agreed to the privacy notice";
  return body;
}

export function staticEnquirySubmitter(t: Translate, accessKey = web3formsKey(), send: typeof fetch = fetch) {
  return async function submitStaticEnquiry(_prev: EnquiryState, formData: FormData): Promise<EnquiryState> {
    const values: Record<string, string> = {};
    for (const key of ENQUIRY_FIELDS) {
      const v = formData.get(key);
      if (typeof v === "string") values[key] = v;
    }

    // Spam trap: real people never see or fill this field. Pretend success, send nothing.
    if (String(formData.get("website") ?? "").trim() !== "") return { status: "sent", email: values.email };

    const parsed = enquirySchema.safeParse({ ...values, kind: formData.get("kind") });
    if (!parsed.success) {
      const codes = enquiryFieldErrors(parsed.error);
      const fieldErrors = Object.fromEntries(Object.entries(codes).map(([k, code]) => [k, t(`validation.${code}`)]));
      return { status: "error", error: t("errorFields"), fieldErrors, values };
    }
    const data = parsed.data;

    if (!accessKey) return { status: "error", error: t("notConnected"), values };

    try {
      const res = await send(WEB3FORMS_ENDPOINT, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify(web3formsBody(data, accessKey, t(`topics.${data.topic}`))),
      });
      if (res.status === 429) return { status: "error", error: t("errorRateLimited"), values };
      const result = (await res.json().catch(() => null)) as { success?: boolean } | null;
      if (!res.ok || result?.success !== true) return { status: "error", error: t("errorGeneric"), values };
    } catch {
      return { status: "error", error: t("errorGeneric"), values };
    }
    return { status: "sent", email: data.email };
  };
}
