import { z } from "zod";
import { ENQUIRY_TOPICS } from "./config";

/** Contact and consultation-booking forms (Phase 2, backlog E3-3). Server-side validation; the API
 *  validates again. Error codes map to messages in site.form.validation. */
export const ENQUIRY_KINDS = ["contact", "consultation"] as const;
export type EnquiryKind = (typeof ENQUIRY_KINDS)[number];

const optionalText = (max: number) =>
  z
    .string()
    .trim()
    .max(max, "tooLong")
    .transform((v) => (v === "" ? undefined : v))
    .optional();

export const enquirySchema = z
  .object({
    kind: z.enum(ENQUIRY_KINDS),
    name: z.string().trim().min(2, "name").max(120, "tooLong"),
    email: z.string().trim().max(254, "tooLong").pipe(z.email("email")),
    company: optionalText(160),
    phone: optionalText(40),
    topic: z.enum(ENQUIRY_TOPICS, "topic"),
    message: optionalText(4000),
    preferredTimes: optionalText(300),
    timezone: optionalText(80),
    consent: z.literal("on", "consent"),
  })
  .superRefine((v, ctx) => {
    // A contact message needs content; a booking can rely on topic and preferred times.
    if (v.kind === "contact" && (!v.message || v.message.length < 10)) {
      ctx.addIssue({ code: "custom", path: ["message"], message: "message" });
    }
    if (v.message && v.message.length > 0 && v.message.length < 10) {
      ctx.addIssue({ code: "custom", path: ["message"], message: "message" });
    }
  });

export type EnquiryInput = z.infer<typeof enquirySchema>;

/** What a form submission returns (server action, or the GitHub Pages version in enquiry-static.ts). */
export type EnquiryState =
  | {
      status: "idle" | "error" | "sent";
      error?: string;
      fieldErrors?: Record<string, string>;
      values?: Record<string, string>;
      email?: string;
    }
  | undefined;

export const ENQUIRY_FIELDS = ["name", "email", "company", "phone", "topic", "message", "preferredTimes", "timezone", "consent"] as const;

/** First error code per field, e.g. { email: "email" }. */
export function enquiryFieldErrors(error: z.ZodError): Record<string, string> {
  const out: Record<string, string> = {};
  for (const issue of error.issues) {
    const key = String(issue.path[0] ?? "");
    if (key && !out[key]) out[key] = issue.message;
  }
  return out;
}

/** API field names (snake_case, as sent in the request body) mapped back to form fields. */
const API_TO_FORM_FIELD: Record<string, (typeof ENQUIRY_FIELDS)[number]> = {
  name: "name",
  email: "email",
  company: "company",
  phone: "phone",
  topic: "topic",
  message: "message",
  preferred_times: "preferredTimes",
  timezone: "timezone",
  consent: "consent",
};

/** Form fields whose own validation message also fits an API rejection. */
const FIELD_CODES: Record<string, string> = { name: "name", topic: "topic", message: "message", consent: "consent" };

/** Error codes (keys of site.form.validation) for fields the API rejected with a 422
 *  `validation_error`, e.g. an email the form accepted but the API's stricter check refused
 *  (`x@example.test`). Returns {} when the body is not a field-level validation error, so the
 *  caller can fall back to the generic "try again" message for real outages. */
export function apiEnquiryFieldErrors(body: unknown): Record<string, string> {
  const err = (body as { error?: { code?: unknown; details?: unknown } } | null)?.error;
  if (!err || err.code !== "validation_error" || !Array.isArray(err.details)) return {};
  const out: Record<string, string> = {};
  for (const detail of err.details as { loc?: unknown }[]) {
    const loc = Array.isArray(detail?.loc) ? detail.loc : [];
    const field = loc[0] === "body" ? API_TO_FORM_FIELD[String(loc[1] ?? "")] : undefined;
    if (!field || out[field]) continue;
    out[field] = field === "email" ? "emailRejected" : field in FIELD_CODES ? FIELD_CODES[field] : "invalid";
  }
  return out;
}

