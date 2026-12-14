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
