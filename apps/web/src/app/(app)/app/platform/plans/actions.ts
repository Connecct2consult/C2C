"use server";

import { revalidatePath } from "next/cache";
import { getTranslations } from "next-intl/server";
import type { FormState } from "@/components/forms";
import { ApiError, api } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { FEATURES, toCents, toCredits } from "@/lib/plans";

const text = (f: FormData, k: string) => String(f.get(k) ?? "").trim();

async function failure(e: unknown): Promise<FormState> {
  const common = await getTranslations("common");
  if (e instanceof ApiError) return { error: e.requestId ? common("errorRef", { message: e.message, ref: e.requestId }) : e.message };
  return { error: common("genericError") };
}

/** Staff: changes a plan for companies that start it from now on. */
export async function savePlan(key: string, _prev: FormState, form: FormData): Promise<FormState> {
  const t = await getTranslations("plans");
  if (!/^[a-z][a-z0-9_]{1,39}$/.test(key)) return { error: (await getTranslations("common"))("invalidRequest") };
  const monthly = toCents(text(form, "monthly"));
  const setup = toCents(text(form, "setup"));
  const credits = toCredits(text(form, "credits"));
  const name = text(form, "name");
  const description = text(form, "description");
  if (!name || name.length > 60 || description.length > 300) return { error: t("invalidName") };
  if (monthly === undefined || setup === undefined) return { error: t("invalidPrice") };
  if (credits === undefined) return { error: t("invalidCredits") };
  try {
    await api(`/v1/platform/plans/${key}`, {
      method: "PUT",
      body: JSON.stringify({
        name,
        description,
        monthly_cents: monthly,
        setup_cents: setup,
        monthly_credits: credits,
        carry_over: form.get("carry_over") === "on",
        available: form.get("available") === "on",
        features: FEATURES.filter((f) => form.get(`feature_${f}`) === "on"),
      }),
    });
  } catch (e) {
    return failure(e);
  }
  revalidatePath("/app/platform/plans");
  return { message: t("saved") };
}

/** Staff: puts a company on a plan. The key comes with the page, so the same form sent twice
 *  starts it (and gives the credits) once. */
export async function startPlan(orgId: string, key: string, _prev: FormState, form: FormData): Promise<FormState> {
  const t = await getTranslations("plans");
  if (!isUuid(orgId) || !/^[\w-]{8,100}$/.test(key)) return { error: (await getTranslations("common"))("invalidRequest") };
  const monthly = toCents(text(form, "monthly"));
  const credits = toCredits(text(form, "credits"));
  const note = text(form, "note");
  const ticked = FEATURES.filter((f) => form.get(`feature_${f}`) === "on");
  const own = form.get("own_features") === "on";
  if (ticked.length && !own) return { error: t("featuresWithoutOwn") };
  const features = own ? ticked : null;
  if (monthly === undefined) return { error: t("invalidPrice") };
  if (credits === undefined) return { error: t("invalidCredits") };
  let out: { applied: boolean };
  try {
    out = await api<{ applied: boolean }>(`/v1/platform/orgs/${orgId}/plan`, {
      method: "POST",
      headers: { "Idempotency-Key": key },
      body: JSON.stringify({ plan_key: text(form, "plan"), monthly_cents: monthly, monthly_credits: credits, features, note }),
    });
  } catch (e) {
    return failure(e);
  }
  revalidatePath("/app/platform/orgs", "layout");
  return { message: out.applied ? t("started") : t("alreadyStarted") };
}

/** Staff: changes only the features of the company's current plan (no new month, no credits). */
export async function changeFeatures(orgId: string, _prev: FormState, form: FormData): Promise<FormState> {
  const t = await getTranslations("plans");
  if (!isUuid(orgId)) return { error: (await getTranslations("common"))("invalidRequest") };
  const reason = text(form, "reason");
  if (reason.length < 3 || reason.length > 300) return { error: t("invalidReason") };
  const features = FEATURES.filter((f) => form.get(`feature_${f}`) === "on");
  try {
    await api(`/v1/platform/orgs/${orgId}/plan/features`, { method: "PUT", body: JSON.stringify({ features, reason }) });
  } catch (e) {
    return failure(e);
  }
  revalidatePath("/app/platform/orgs", "layout");
  return { message: t("featuresChanged") };
}

export async function endPlan(orgId: string, _prev: FormState, form: FormData): Promise<FormState> {
  const t = await getTranslations("plans");
  if (!isUuid(orgId)) return { error: (await getTranslations("common"))("invalidRequest") };
  const reason = text(form, "reason");
  if (reason.length < 3 || reason.length > 300) return { error: t("invalidReason") };
  try {
    await api(`/v1/platform/orgs/${orgId}/plan/end`, { method: "POST", body: JSON.stringify({ reason }) });
  } catch (e) {
    return failure(e);
  }
  revalidatePath("/app/platform/orgs", "layout");
  return { message: t("ended") };
}
