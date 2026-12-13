export interface Quote { date: string; value: number; source?: string }
export type PartialQuotes = Partial<Quotes>;
export interface Quotes { brent: Quote; wti: Quote; ptax: Quote }
export const QUOTE_LIMITS = {
  brent: { freshness: 10, publication: 14 },
  wti: { freshness: 10, publication: 14 },
  ptax: { freshness: 4, publication: 7 },
} as const;
export const DAY_MS = 86400000;
export const QUOTE_KEYS = ["brent", "wti", "ptax"] as const;
export const PTAX_RESERVE: Quote = { date: "2026-06-25", value: 5.1689 };

function record(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === "object" && !Array.isArray(value);
}
export function validDate(value: unknown): value is string {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const time = Date.parse(value);
  return Number.isFinite(time) && new Date(time).toISOString().slice(0, 10) === value;
}
export function validQuote(value: unknown): value is Quote {
  return record(value) && validDate(value.date) && typeof value.value === "number" && Number.isFinite(value.value) && value.value > 0;
}
export function validQuotes(value: unknown, now = Date.now()): value is PartialQuotes {
  if (!record(value)) return false;
  const keys = Object.keys(value);
  return keys.length > 0 && keys.every(key => QUOTE_KEYS.includes(key as keyof Quotes) && validDatedQuote(value[key], now));
}
export function validDatedQuote(value: unknown, now: number): value is Quote {
  return validQuote(value) && Date.parse(value.date) <= utcDay(now);
}
function utcDay(now: number) { return Math.floor(now / DAY_MS) * DAY_MS; }
export function referenceAge(quote: Quote, now = Date.now()) {
  return (utcDay(now) - Date.parse(quote.date)) / DAY_MS;
}
export function publishableQuotes(value: unknown, now = Date.now()): value is PartialQuotes {
  return validQuotes(value, now) && QUOTE_KEYS.every(key => {
    const quote = value[key];
    return !quote || referenceAge(quote, now) <= QUOTE_LIMITS[key].publication;
  });
}
export function quoteStatus(key: keyof Quotes, quote: Quote, origin: "snapshot" | "fallback", freshness: "fresh" | "stale" | "unknown", now = Date.now()) {
  if (origin === "fallback") return "fallback";
  return freshness !== "fresh" || referenceAge(quote, now) > QUOTE_LIMITS[key].freshness ? "stale" : "fresh";
}
export function quoteLabel(status: ReturnType<typeof quoteStatus>, locale: string) {
  const labels = { fresh: ["SNAPSHOT DIÁRIO", "DAILY SNAPSHOT"], stale: ["SNAPSHOT DEFASADO", "STALE SNAPSHOT"], fallback: ["RESERVA", "FALLBACK"] };
  return labels[status][locale === "pt" ? 0 : 1];
}
