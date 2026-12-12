import { z } from "zod";

export const credentialsSchema = z.object({
  email: z.email("Enter a valid email address").max(320),
  password: z.string().min(8, "Use at least 8 characters").max(128),
});

export function fieldErrors(error: z.ZodError): Record<string, string> {
  const out: Record<string, string> = {};
  for (const issue of error.issues) {
    const key = String(issue.path[0] ?? "form");
    out[key] ??= issue.message;
  }
  return out;
}
