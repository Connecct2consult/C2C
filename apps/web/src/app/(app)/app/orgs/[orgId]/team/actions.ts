"use server";

import { revalidatePath } from "next/cache";
import { getTranslations } from "next-intl/server";
import type { FormState } from "@/components/forms";
import { ApiError, api } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { FACES } from "@/lib/faces";
import type { TeamMember } from "@/lib/tasks";

/** Changes an AI employee's name and face for the whole company; an empty name goes back to the
 *  usual one. The API checks both, and that the person is an owner or admin. */
export async function renameEmployee(orgId: string, key: string, _prev: FormState, formData: FormData): Promise<FormState> {
  const c = await getTranslations("common");
  const t = await getTranslations("team");
  if (!isUuid(orgId) || !/^[a-z_]{2,40}$/.test(key)) return { error: c("invalidRequest") };
  const name = String(formData.get("name") ?? "").trim();
  const face = String(formData.get("face") ?? "");
  if (!FACES.includes(face)) return { error: c("invalidRequest") };
  try {
    await api<TeamMember>(`/v1/orgs/${orgId}/team/${key}`, { method: "PATCH", body: JSON.stringify({ name: name || null, face }) });
  } catch (e) {
    if (!(e instanceof ApiError)) return { error: c("genericError") };
    return { fieldErrors: { name: e.status === 422 ? t("nameRule") : e.message } };
  }
  revalidatePath(`/app/orgs/${orgId}`, "layout"); // the name is shown on most pages
  return { message: t("saved") };
}
