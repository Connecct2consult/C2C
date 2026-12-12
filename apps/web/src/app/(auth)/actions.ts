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
  const { data, error } = await supabase.auth.signUp({
    ...parsed.data,
    options: { emailRedirectTo: `${site}/auth/callback` },
  });
  // Generic message: provider errors can reveal whether an email is registered.
  if (error) return { error: (await getTranslations("auth"))("signUpFailed") };
  if (data.session) redirect("/app"); // email confirmation disabled (e.g. local dev)
  return { message: (await getTranslations("auth"))("checkEmail") };
}

export async function signOut(): Promise<void> {
  const supabase = await createSupabaseServerClient();
  await supabase.auth.signOut();
  redirect("/login");
}
