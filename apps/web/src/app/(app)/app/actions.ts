"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { z } from "zod";
import type { FormState } from "@/components/forms";
import { ApiError, api } from "@/lib/api";
import type { Invite } from "@/lib/types";

// Validation messages are i18n keys under "validation".
const orgSchema = z.object({ name: z.string().trim().min(2, "nameMin").max(200) });
const inviteSchema = z.object({ email: z.email("email"), role: z.string().min(1, "required") });
const uuid = z.uuid();

async function apiMessage(e: unknown): Promise<string> {
  const t = await getTranslations("common");
  if (e instanceof ApiError) return e.requestId ? t("errorRef", { message: e.message, ref: e.requestId }) : e.message;
  return t("genericError");
}

async function v(key: string): Promise<string> {
  return (await getTranslations("validation"))(key);
}

export async function createOrg(_prev: FormState, formData: FormData): Promise<FormState> {
  const parsed = orgSchema.safeParse({ name: formData.get("name") });
  if (!parsed.success) return { fieldErrors: { name: await v(parsed.error.issues[0].message) } };
  let orgId: string;
  try {
    orgId = (await api<{ id: string }>("/v1/orgs", { method: "POST", body: JSON.stringify(parsed.data) })).id;
  } catch (e) {
    return { error: await apiMessage(e) };
  }
  revalidatePath("/app");
  redirect(`/app/orgs/${orgId}/members`);
}

export async function renameOrg(orgId: string, _prev: FormState, formData: FormData): Promise<FormState> {
  if (!uuid.safeParse(orgId).success) return { error: (await getTranslations("members"))("invalidOrg") };
  const parsed = orgSchema.safeParse({ name: formData.get("name") });
  if (!parsed.success) return { fieldErrors: { name: await v(parsed.error.issues[0].message) } };
  try {
    await api(`/v1/orgs/${orgId}`, { method: "PATCH", body: JSON.stringify(parsed.data) });
  } catch (e) {
    return { error: await apiMessage(e) };
  }
  revalidatePath("/app", "layout");
  return { message: (await getTranslations("settings"))("renamed") };
}

export async function deleteOrg(orgId: string, orgName: string, _prev: FormState, formData: FormData): Promise<FormState> {
  if (!uuid.safeParse(orgId).success) return { error: (await getTranslations("members"))("invalidOrg") };
  const confirmName = String(formData.get("confirm_name") ?? "");
  // Checked here for a quick message; the API checks again and is the authority.
  if (confirmName.trim() !== orgName) return { fieldErrors: { confirm_name: (await getTranslations("settings"))("confirmMismatch") } };
  try {
    await api(`/v1/orgs/${orgId}`, { method: "DELETE", body: JSON.stringify({ confirm_name: confirmName }) });
  } catch (e) {
    if (e instanceof ApiError && e.code === "mfa_required") return { error: (await getTranslations("settings"))("mfaNeeded") };
    return { error: await apiMessage(e) };
  }
  revalidatePath("/app", "layout");
  redirect("/app");
}

export type InviteState = (NonNullable<FormState> & { acceptUrl?: string }) | undefined;

export async function inviteMember(orgId: string, _prev: InviteState, formData: FormData): Promise<InviteState> {
  if (!uuid.safeParse(orgId).success) return { error: (await getTranslations("members"))("invalidOrg") };
  const parsed = inviteSchema.safeParse({ email: formData.get("email"), role: formData.get("role") });
  if (!parsed.success) return { fieldErrors: { email: await v(parsed.error.issues[0].message) } };
  try {
    const inv = await api<Invite>(`/v1/orgs/${orgId}/invitations`, { method: "POST", body: JSON.stringify(parsed.data) });
    revalidatePath(`/app/orgs/${orgId}/members`);
    // Email delivery is not integrated yet (Phase 9): the inviter shares this link themselves.
    return { message: (await getTranslations("members"))("invited", { email: inv.email }), acceptUrl: inv.accept_url ?? undefined };
  } catch (e) {
    return { error: await apiMessage(e) };
  }
}

export async function changeRole(orgId: string, memberId: string, _prev: FormState, formData: FormData): Promise<FormState> {
  if (!uuid.safeParse(orgId).success || !uuid.safeParse(memberId).success) return { error: (await getTranslations("common"))("invalidRequest") };
  const role = String(formData.get("role") ?? "");
  try {
    await api(`/v1/orgs/${orgId}/members/${memberId}`, { method: "PATCH", body: JSON.stringify({ role }) });
  } catch (e) {
    return { error: await apiMessage(e) };
  }
  revalidatePath(`/app/orgs/${orgId}/members`);
  return { message: (await getTranslations("members"))("roleUpdated") };
}

export async function acceptInvitation(token: string): Promise<FormState> {
  let orgId: string;
  try {
    orgId = (await api<{ id: string }>("/v1/invitations/accept", { method: "POST", body: JSON.stringify({ token }) })).id;
  } catch (e) {
    return { error: await apiMessage(e) };
  }
  redirect(`/app/orgs/${orgId}/members`);
}
