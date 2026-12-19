"use server";

import { revalidatePath } from "next/cache";
import { getTranslations } from "next-intl/server";
import type { FormState } from "@/components/forms";
import { ApiError, api } from "@/lib/api";
import { commentProblem } from "@/lib/approvals";
import { isUuid } from "@/lib/business";

async function apiMessage(e: unknown): Promise<string> {
  const t = await getTranslations("common");
  if (e instanceof ApiError) return e.requestId ? t("errorRef", { message: e.message, ref: e.requestId }) : e.message;
  return t("genericError");
}

const DECISIONS = new Set(["approved", "rejected", "changes_requested"]);

/** Approves (the action is carried out at once), rejects, or asks for changes. */
export async function decideApproval(
  orgId: string,
  approvalId: string,
  _prev: FormState,
  formData: FormData,
): Promise<FormState> {
  if (!isUuid(orgId) || !isUuid(approvalId)) return { error: (await getTranslations("common"))("invalidRequest") };
  const t = await getTranslations("approvals");
  const decision = String(formData.get("decision") ?? "");
  const comment = String(formData.get("comment") ?? "").trim();
  if (!DECISIONS.has(decision)) return { error: t("pickDecision") };
  const problem = commentProblem(decision, comment);
  if (problem) return { fieldErrors: { comment: t(`comment.${problem}`) } };
  try {
    await api(`/v1/orgs/${orgId}/approvals/${approvalId}/decide`, {
      method: "POST",
      body: JSON.stringify({ decision, comment: comment || null }),
    });
  } catch (e) {
    return { error: await apiMessage(e) };
  }
  revalidatePath(`/app/orgs/${orgId}/approvals`);
  revalidatePath(`/app/orgs/${orgId}/approvals/${approvalId}`);
  return { message: t(`done.${decision}`) };
}

/** Lets (or stops) the person who asked approving this kind of action themselves. */
export async function setSelfApproval(orgId: string, actionType: string, allow: boolean): Promise<FormState> {
  if (!isUuid(orgId) || !/^[a-z_]+\.[a-z_]+$/.test(actionType)) {
    return { error: (await getTranslations("common"))("invalidRequest") };
  }
  try {
    await api(`/v1/orgs/${orgId}/approvals/policies/${actionType}`, {
      method: "PUT",
      body: JSON.stringify({ allow_self_approval: allow }),
    });
  } catch (e) {
    return { error: await apiMessage(e) };
  }
  revalidatePath(`/app/orgs/${orgId}/approvals`);
  return undefined;
}
