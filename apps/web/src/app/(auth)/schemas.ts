import { z } from "zod";

// Messages are i18n KEYS under "validation" (messages/<locale>.json); actions translate them.
export const credentialsSchema = z.object({
  email: z.email("email").max(320),
  password: z.string().min(8, "passwordMin").max(128),
});

/** Changing the password while signed in (Security page). The current one is checked again. */
export const passwordChangeSchema = z
  .object({
    current: z.string().min(1, "required").max(128),
    password: z.string().min(8, "passwordMin").max(128),
    confirm: z.string().max(128),
  })
  .refine((v) => v.confirm === v.password, { message: "passwordMismatch", path: ["confirm"] })
  .refine((v) => v.password !== v.current, { message: "passwordSame", path: ["password"] });

export function fieldErrors(error: z.ZodError): Record<string, string> {
  const out: Record<string, string> = {};
  for (const issue of error.issues) {
    const key = String(issue.path[0] ?? "form");
    out[key] ??= issue.message;
  }
  return out;
}

export function translateErrors(errors: Record<string, string>, t: (key: string) => string): Record<string, string> {
  return Object.fromEntries(Object.entries(errors).map(([k, v]) => [k, t(v)]));
}
