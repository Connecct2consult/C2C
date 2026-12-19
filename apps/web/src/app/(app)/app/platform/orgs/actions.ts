"use server";

import { revalidatePath } from "next/cache";
import { getTranslations } from "next-intl/server";
import type { FormState } from "@/components/forms";
import { ApiError, api } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { formatNumber } from "@/lib/format";

type AdjustOut = { applied: boolean; balance: number; reserved: number };

/** Staff: add (or, with a minus sign, remove) an organisation's AI credits, with a reason. The
 *  key comes with the form when the page is drawn, so sending the same form twice changes the
 *  balance once (the API checks it). */
export async function adjustCredits(orgId: string, key: string, _prev: FormState, formData: FormData): Promise<FormState> {
  const common = await getTranslations("common");
  if (!isUuid(orgId) || !/^[\w-]{8,100}$/.test(key)) return { error: common("invalidRequest") };
  const t = await getTranslations("staff");
  const amount = Number(String(formData.get("amount") ?? "").trim());
  const reason = String(formData.get("reason") ?? "").trim();
  if (!Number.isFinite(amount) || amount === 0 || Math.abs(amount) > 100000 || reason.length < 3 || reason.length > 300) {
    return { error: t("creditsInvalid") };
  }
  let out: AdjustOut;
  try {
    out = await api<AdjustOut>(`/v1/platform/orgs/${orgId}/credits`, {
      method: "POST",
      headers: { "Idempotency-Key": key },
      body: JSON.stringify({ amount: Math.round(amount * 1000) / 1000, reason }),
    });
  } catch (e) {
    if (e instanceof ApiError) return { error: e.requestId ? common("errorRef", { message: e.message, ref: e.requestId }) : e.message };
    return { error: common("genericError") };
  }
  revalidatePath("/app/platform/orgs");
  const balance = formatNumber(Math.round(out.balance * 1000) / 1000);
  return { message: out.applied ? t("creditsSaved", { balance }) : t("creditsAlready", { balance }) };
}
