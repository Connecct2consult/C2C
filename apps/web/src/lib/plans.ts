import type { ApiSchemas } from "./types";

export type Plan = ApiSchemas["PlanOut"];
export type OrgPlan = ApiSchemas["OrgPlanOut"];

/** What a plan can include. The API refuses the rest (modules/billing/features.py). */
export const FEATURES = ["ai_requests", "files", "reports"] as const satisfies readonly Plan["features"][number][];

/** "299", "1,499" or "299.50" to cents, without floating point; empty: null; anything else: undefined. */
export function toCents(value: string): number | null | undefined {
  const v = value.trim().replace(/^\$/, "").replaceAll(",", "");
  if (v === "") return null;
  const m = /^(\d{1,7})(?:\.(\d{1,2}))?$/.exec(v);
  if (!m) return undefined;
  const cents = Number(m[1]) * 100 + Number((m[2] ?? "").padEnd(2, "0"));
  return cents <= 100_000_000 ? cents : undefined;
}

/** Cents to the plain text of a price field: 29900 to "299", 29950 to "299.50". */
export function fromCents(cents: number | null): string {
  if (cents === null) return "";
  const rest = cents % 100;
  return `${Math.floor(cents / 100)}${rest ? `.${String(rest).padStart(2, "0")}` : ""}`;
}

/** Cents to the exact decimal text that formatMoney takes. */
export function centsText(cents: number): string {
  return `${Math.floor(cents / 100)}.${String(cents % 100).padStart(2, "0")}`;
}

/** Credits a month: empty: null (not decided); not a number from 0 to 100,000: undefined. */
export function toCredits(value: string): number | null | undefined {
  const v = value.trim().replaceAll(",", "");
  if (v === "") return null;
  if (!/^\d{1,6}(\.\d{1,3})?$/.test(v)) return undefined;
  return Number(v) <= 100_000 ? Number(v) : undefined;
}
