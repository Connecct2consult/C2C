"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { z } from "zod";
import type { FormState } from "@/components/forms";
import { ApiError, api } from "@/lib/api";
import type { Invite } from "@/lib/types";

const orgSchema = z.object({ name: z.string().trim().min(2, "Use at least 2 characters").max(200) });
const inviteSchema = z.object({ email: z.email("Enter a valid email address"), role: z.string().min(1) });
const uuid = z.uuid();

function apiMessage(e: unknown): string {
  if (e instanceof ApiError) return e.requestId ? `${e.message} (ref ${e.requestId})` : e.message;
  return "Something went wrong. Please try again.";
}

export async function createOrg(_prev: FormState, formData: FormData): Promise<FormState> {
  const parsed = orgSchema.safeParse({ name: formData.get("name") });
  if (!parsed.success) return { fieldErrors: { name: parsed.error.issues[0].message } };
  let orgId: string;
  try {
    orgId = (await api<{ id: string }>("/v1/orgs", { method: "POST", body: JSON.stringify(parsed.data) })).id;
  } catch (e) {
    return { error: apiMessage(e) };
  }
  revalidatePath("/app");
  redirect(`/app/orgs/${orgId}/members`);
}

export type InviteState = (NonNullable<FormState> & { acceptUrl?: string }) | undefined;

export async function inviteMember(orgId: string, _prev: InviteState, formData: FormData): Promise<InviteState> {
  if (!uuid.safeParse(orgId).success) return { error: "Invalid organization" };
  const parsed = inviteSchema.safeParse({ email: formData.get("email"), role: formData.get("role") });
  if (!parsed.success) return { fieldErrors: { email: parsed.error.issues[0].message } };
  try {
    const inv = await api<Invite>(`/v1/orgs/${orgId}/invitations`, { method: "POST", body: JSON.stringify(parsed.data) });
    revalidatePath(`/app/orgs/${orgId}/members`);
    // Email delivery is not integrated yet (Phase 9): the inviter shares this link themselves.
    return { message: `Invitation created for ${inv.email}. Email delivery is not connected yet — share this link:`, acceptUrl: inv.accept_url ?? undefined };
  } catch (e) {
    return { error: apiMessage(e) };
  }
}

export async function changeRole(orgId: string, memberId: string, _prev: FormState, formData: FormData): Promise<FormState> {
  if (!uuid.safeParse(orgId).success || !uuid.safeParse(memberId).success) return { error: "Invalid request" };
  const role = String(formData.get("role") ?? "");
  try {
    await api(`/v1/orgs/${orgId}/members/${memberId}`, { method: "PATCH", body: JSON.stringify({ role }) });
  } catch (e) {
    return { error: apiMessage(e) };
  }
  revalidatePath(`/app/orgs/${orgId}/members`);
  return { message: "Role updated" };
}

export async function acceptInvitation(token: string): Promise<FormState> {
  let orgId: string;
  try {
    orgId = (await api<{ id: string }>("/v1/invitations/accept", { method: "POST", body: JSON.stringify({ token }) })).id;
  } catch (e) {
    return { error: apiMessage(e) };
  }
  redirect(`/app/orgs/${orgId}/members`);
}
