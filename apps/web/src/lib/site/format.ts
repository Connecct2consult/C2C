/** Whole-dollar price for marketing display, e.g. 299 -> "$299". */
export function formatPrice(amount: number, locale = "en", currency = "USD"): string {
  return new Intl.NumberFormat(locale, { style: "currency", currency, maximumFractionDigits: 0 }).format(amount);
}
