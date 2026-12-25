/** Locale-aware formatting. Money is passed as a decimal STRING (never a float) so amounts such as
 *  0.1 + 0.2 never drift; Intl formats strings exactly. */
export function formatMoney(amount: string, currency: string, locale = "en"): string {
  if (!/^-?\d+(\.\d+)?$/.test(amount)) throw new Error(`Not a decimal amount: ${amount}`);
  // Intl.NumberFormat accepts decimal strings at runtime (ES2023); the TS lib types lag behind.
  return new Intl.NumberFormat(locale, { style: "currency", currency }).format(amount as unknown as number);
}

export function formatNumber(value: number, locale = "en"): string {
  return new Intl.NumberFormat(locale).format(value);
}

/** AI credits as shown to a company: one decimal at most, the same on every page. */
export function formatCredits(value: number, locale = "en"): string {
  return formatNumber(Math.round(value * 10) / 10, locale);
}

export function formatDate(value: string | Date, locale = "en", timeZone = "UTC"): string {
  return new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeZone }).format(new Date(value));
}

export function formatDateTime(value: string | Date, locale = "en", timeZone = "UTC"): string {
  return new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short", timeZone }).format(new Date(value));
}

/** Time of day with seconds, e.g. a task's timeline (UTC, like the other dates in the app). */
export function formatTime(value: string | Date, locale = "en", timeZone = "UTC"): string {
  return new Intl.DateTimeFormat(locale, { timeStyle: "medium", timeZone }).format(new Date(value));
}
