/** A company's financial records (API /v1/orgs/{org}/finance, migration 0042). Amounts travel as
 *  decimal strings and are never turned into floats for sums: the API adds them up, per currency. */

export type FinanceKind = "income" | "expense";

export type FinancialRecord = {
  id: string;
  entry_date: string;
  kind: FinanceKind;
  category: string;
  amount: string;
  currency: string;
  description: string | null;
  client_id: string | null;
  client_name: string | null;
  project_id: string | null;
  project_name: string | null;
  created_at: string;
  updated_at: string;
};

export type FinancialRecordPage = { items: FinancialRecord[]; total: number };

export type MoneyLine = {
  month: string;
  currency: string;
  income: string;
  expense: string;
  net: string;
  count: number;
};

export type FinanceSummary = {
  start: string;
  end: string;
  totals: MoneyLine[];
  months: MoneyLine[];
  categories: { kind: FinanceKind; category: string; currency: string; total: string; count: number }[];
};

export const FINANCE_PAGE_SIZE = 50;
export const KINDS: readonly FinanceKind[] = ["income", "expense"];
/** Offered in the currency list; any three-letter code is accepted. */
export const COMMON_CURRENCIES = ["USD", "EUR", "GBP", "PKR", "AED", "SAR", "INR", "CAD", "AUD"] as const;

const DAY = /^\d{4}-\d{2}-\d{2}$/;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** "2026-03-05" for a day, in UTC (as the API keeps dates). */
export function isoDay(d: Date): string {
  return d.toISOString().slice(0, 10);
}

/** The last 12 months, this one included: the period the page shows when none is chosen. */
export function defaultPeriod(today: string): { start: string; end: string } {
  const [y, m] = today.split("-").map(Number);
  const index = y * 12 + (m - 1) - 11;
  const start = `${Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, "0")}-01`;
  return { start, end: today };
}

/** A real calendar day ("2026-02-31" is not). */
export function isDay(value: unknown): value is string {
  if (typeof value !== "string" || !DAY.test(value)) return false;
  const d = new Date(`${value}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && isoDay(d) === value && value >= "2000-01-01";
}

/** The longest period the API sums up at once (about three years). */
export const MAX_PERIOD_DAYS = 3 * 366 + 31;

/** A period from the address (?start=&end=), or the default one when it is missing, wrong or too long. */
export function periodFrom(start: unknown, end: unknown, today: string): { start: string; end: string } {
  if (!isDay(start) || !isDay(end) || end < start) return defaultPeriod(today);
  const days = (Date.parse(`${end}T00:00:00Z`) - Date.parse(`${start}T00:00:00Z`)) / 86_400_000;
  return days > MAX_PERIOD_DAYS ? defaultPeriod(today) : { start, end };
}

/** "March 2026" for the first day of a month. */
export function formatMonth(day: string, locale = "en"): string {
  return new Intl.DateTimeFormat(locale, { month: "long", year: "numeric", timeZone: "UTC" }).format(
    new Date(`${day}T00:00:00Z`),
  );
}

/** An amount typed by a person ("1,250.5", " 12 ") as the API takes it ("1250.50"), or null. */
export function cleanAmount(raw: string): string | null {
  const text = raw.trim().replace(/,/g, "");
  if (!/^\d{1,12}(\.\d{1,2})?$/.test(text)) return null;
  const [whole, part = ""] = text.split(".");
  const value = `${whole.replace(/^0+(?=\d)/, "")}.${part.padEnd(2, "0")}`;
  return value === "0.00" ? null : value;
}

export type RecordBody = {
  entry_date: string;
  kind: FinanceKind;
  category: string;
  amount: string;
  currency: string;
  description: string | null;
  client_id: string | null;
  project_id: string | null;
};

/** Reads and checks the form. Each error value is a message key in finance.errors. */
export function readRecordForm(
  data: FormData,
  today: string,
): { body: RecordBody; errors?: undefined } | { body?: undefined; errors: Record<string, string> } {
  const get = (k: string) => String(data.get(k) ?? "").trim();
  const errors: Record<string, string> = {};
  const entry_date = get("entry_date");
  const latest = `${Number(today.slice(0, 4)) + 1}${today.slice(4)}`;
  if (!isDay(entry_date) || entry_date > latest) errors.entry_date = "date";
  const kind = get("kind") as FinanceKind;
  if (!KINDS.includes(kind)) errors.kind = "kind";
  const category = get("category").replace(/\s+/g, " ");
  if (category.length < 1 || category.length > 80) errors.category = "category";
  const amount = cleanAmount(get("amount"));
  if (!amount) errors.amount = "amount";
  const currency = get("currency").toUpperCase();
  if (!/^[A-Z]{3}$/.test(currency)) errors.currency = "currency";
  const description = get("description");
  if (description.length > 1000) errors.description = "description";
  if (Object.keys(errors).length || !amount) return { errors };
  const link = (k: string) => (UUID.test(get(k)) ? get(k) : null);
  return {
    body: {
      entry_date,
      kind,
      category,
      amount,
      currency,
      description: description || null,
      client_id: link("client_id"),
      project_id: link("project_id"),
    },
  };
}
