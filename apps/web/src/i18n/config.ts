/** Locale settings (DECISION_LOG D-18, D-25). English only until Phase 10 adds translations;
 *  adding a language = add messages/<locale>.json and list it here. */
export const locales = ["en"] as const;
export type Locale = (typeof locales)[number];
export const defaultLocale: Locale = "en";

/** Scripts that read right-to-left. Arabic is planned (Phase 10); the layout already uses
 *  logical (start/end) utilities so it flips without a rewrite. */
const RTL = new Set(["ar", "he", "fa", "ur"]);

export function textDirection(locale: string): "rtl" | "ltr" {
  return RTL.has(locale.split("-")[0]) ? "rtl" : "ltr";
}
