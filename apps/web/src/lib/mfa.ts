import type { SupabaseClient } from "@supabase/supabase-js";

/** 6 digits, ignoring spaces people type when copying from an app ("123 456"). */
export function normaliseCode(raw: FormDataEntryValue | null | undefined): string | null {
  const code = String(raw ?? "").replace(/\s+/g, "");
  return /^\d{6}$/.test(code) ? code : null;
}

/** True when this session still has to pass the second step (password done, code not yet). */
export async function needsMfaStep(supabase: SupabaseClient): Promise<boolean> {
  const { data } = await supabase.auth.mfa.getAuthenticatorAssuranceLevel();
  return data?.currentLevel === "aal1" && data.nextLevel === "aal2";
}

export function mfaStepPath(next: string): string {
  return `/login/mfa?next=${encodeURIComponent(next)}`;
}
