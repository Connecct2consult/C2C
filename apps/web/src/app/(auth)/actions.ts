"use server";

import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";
import type { FormState } from "@/components/forms";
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
  redirect(safeNextPath(formData.get("next")?.toString()));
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
