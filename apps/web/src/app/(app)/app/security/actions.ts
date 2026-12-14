"use server";

import { revalidatePath } from "next/cache";
import { getTranslations } from "next-intl/server";
import type { FormState } from "@/components/forms";
import { api } from "@/lib/api";
import { normaliseCode } from "@/lib/mfa";
import { createSupabaseServerClient } from "@/lib/supabase/server";

export type EnrolState = (NonNullable<FormState> & { factorId?: string; qr?: string; secret?: string }) | undefined;

/** Step 1: create a new authenticator-app factor and hand back its QR code and key. */
export async function startMfaEnrolment(): Promise<EnrolState> {
  const t = await getTranslations("mfa");
  const supabase = await createSupabaseServerClient();
  // Clear any half-finished earlier attempt so it cannot block this one.
  const { data: list } = await supabase.auth.mfa.listFactors();
  for (const f of list?.all ?? []) {
    if (f.status === "unverified") await supabase.auth.mfa.unenroll({ factorId: f.id });
  }
  const { data, error } = await supabase.auth.mfa.enroll({ factorType: "totp", friendlyName: "Authenticator app" });
  if (error || !data) return { error: t("enrolFailed") };
  return { factorId: data.id, qr: data.totp.qr_code, secret: data.totp.secret };
}

/** Step 2: the first code proves the app is set up; this also upgrades the session to aal2. */
export async function confirmMfaEnrolment(factorId: string, prev: EnrolState, formData: FormData): Promise<EnrolState> {
  const t = await getTranslations("mfa");
  const code = normaliseCode(formData.get("code"));
  if (!code) return { ...prev, error: undefined, fieldErrors: { code: t("codeFormat") } };
  const supabase = await createSupabaseServerClient();
  const { error } = await supabase.auth.mfa.challengeAndVerify({ factorId, code });
  if (error) return { ...prev, fieldErrors: undefined, error: t("badCode") };
  revalidatePath("/app", "layout");
  return { message: t("enabled") };
}

export type CodesState = { codes?: string[]; error?: string } | undefined;

/** Ten new one-time recovery codes (replacing any older ones). Shown once; the API keeps hashes only. */
export async function createRecoveryCodes(): Promise<CodesState> {
  const t = await getTranslations("mfa");
  try {
    const { codes } = await api<{ codes: string[] }>("/v1/me/mfa/recovery-codes", { method: "POST" });
    return { codes };
  } catch {
    return { error: t("codesFailed") };
  }
}

/** Turning it off needs a current code, so an unattended signed-in browser is not enough. */
export async function disableMfa(factorId: string, _prev: FormState, formData: FormData): Promise<FormState> {
  const t = await getTranslations("mfa");
  const code = normaliseCode(formData.get("code"));
  if (!code) return { fieldErrors: { code: t("codeFormat") } };
  const supabase = await createSupabaseServerClient();
  const verified = await supabase.auth.mfa.challengeAndVerify({ factorId, code });
  if (verified.error) return { error: t("badCode") };
  const { error } = await supabase.auth.mfa.unenroll({ factorId });
  if (error) return { error: t("disableFailed") };
  // Old recovery codes must not survive into a later set-up. Best effort: if this fails, a later
  // "Create new codes" replaces them anyway.
  await api("/v1/me/mfa/recovery-codes", { method: "DELETE" }).catch(() => undefined);
  revalidatePath("/app", "layout");
  return { message: t("disabled") };
}
