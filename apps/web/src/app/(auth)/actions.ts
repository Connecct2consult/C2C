"use server";

import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";
import type { FormState } from "@/components/forms";
import { ApiError, api } from "@/lib/api";
import { mfaStepPath, needsMfaStep, normaliseCode, normaliseRecoveryCode } from "@/lib/mfa";
import { safeNextPath } from "@/lib/routes";
import { createSupabaseServerClient } from "@/lib/supabase/server";
import { credentialsSchema, fieldErrors, translateErrors } from "./schemas";

export async function signIn(_prev: FormState, formData: FormData): Promise<FormState> {
  const parsed = credentialsSchema.safeParse({ email: formData.get("email"), password: formData.get("password") });
  if (!parsed.success) return { fieldErrors: translateErrors(fieldErrors(parsed.error), await getTranslations("validation")) };
  const supabase = await createSupabaseServerClient();
  const { error } = await supabase.auth.signInWithPassword(parsed.data);
  // One generic message: do not reveal whether the email exists.
  if (error) return { error: (await getTranslations("auth"))("badCredentials") };
  const next = safeNextPath(formData.get("next")?.toString());
  redirect((await needsMfaStep(supabase)) ? mfaStepPath(next) : next);
}

/** Second step of logging in for people who switched on two-factor sign-in. */
export async function verifyMfaLogin(_prev: FormState, formData: FormData): Promise<FormState> {
  const t = await getTranslations("mfa");
  const code = normaliseCode(formData.get("code"));
  if (!code) return { fieldErrors: { code: t("codeFormat") } };
  const supabase = await createSupabaseServerClient();
  const next = safeNextPath(formData.get("next")?.toString());
  const { data } = await supabase.auth.mfa.listFactors();
  const factor = data?.totp[0];
  if (!factor) redirect(next); // nothing to verify
  const { error } = await supabase.auth.mfa.challengeAndVerify({ factorId: factor.id, code });
  if (error) return { error: t("badCode") };
  redirect(next);
}

/** Lost phone: a saved recovery code switches two-factor sign-in off (the API removes the factor
 *  and cancels the other codes). The person then sets it up again on the Security page. */
export async function recoverWithCode(_prev: FormState, formData: FormData): Promise<FormState> {
  const t = await getTranslations("mfa");
  const code = normaliseRecoveryCode(formData.get("recoveryCode"));
  if (!code) return { fieldErrors: { recoveryCode: t("recoveryCodeFormat") } };
  try {
    await api("/v1/me/mfa/recover", { method: "POST", body: JSON.stringify({ code }) });
  } catch (e) {
    if (e instanceof ApiError && e.code === "invalid_recovery_code") return { error: t("badRecoveryCode") };
    if (e instanceof ApiError && e.code === "rate_limited") return { error: t("recoverTooMany") };
    return { error: t("recoverUnavailable") };
  }
  // The session still lists the removed factor until it is refreshed; refresh so the code step
  // is no longer asked for.
  const supabase = await createSupabaseServerClient();
  await supabase.auth.refreshSession();
  redirect("/app/security?recovered=1");
}

export async function signUp(_prev: FormState, formData: FormData): Promise<FormState> {
  const parsed = credentialsSchema.safeParse({ email: formData.get("email"), password: formData.get("password") });
  if (!parsed.success) return { fieldErrors: translateErrors(fieldErrors(parsed.error), await getTranslations("validation")) };
  const supabase = await createSupabaseServerClient();
  const site = process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3000";
  // Where to go afterwards (e.g. back to an invitation); same-site paths only.
  const next = safeNextPath(formData.get("next")?.toString());
  const { data, error } = await supabase.auth.signUp({
    ...parsed.data,
    options: { emailRedirectTo: `${site}/auth/callback?next=${encodeURIComponent(next)}` },
  });
  // Generic message: provider errors can reveal whether an email is registered.
  if (error) return { error: (await getTranslations("auth"))("signUpFailed") };
  if (data.session) redirect(next); // email confirmation disabled (e.g. local dev)
  return { message: (await getTranslations("auth"))("checkEmail") };
}

/** Optional `next` (same-site only) sends the person back there after they log in again,
 *  e.g. switching accounts on an invitation page. */
export async function signOut(formData?: FormData): Promise<void> {
  const supabase = await createSupabaseServerClient();
  await supabase.auth.signOut();
  const next = formData?.get("next")?.toString();
  redirect(next ? `/login?next=${encodeURIComponent(safeNextPath(next))}` : "/login");
}
