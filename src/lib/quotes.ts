export interface Quote { date: string; value: number }
export interface Quotes { brent: Quote; wti: Quote; ptax: Quote }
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
export function validQuotes(value: unknown, now = Date.now()): value is Quotes {
  if (!record(value)) return false;
  return QUOTE_KEYS.every(key => {
    const quote = value[key];
    return validQuote(quote) && Date.parse(quote.date) <= utcDay(now);
  });
}
function utcDay(now: number) { return Math.floor(now / DAY_MS) * DAY_MS; }
export function referenceAge(quote: Quote, now = Date.now()) {
  return (utcDay(now) - Date.parse(quote.date)) / DAY_MS;
}
export function publishableQuotes(value: unknown, now = Date.now()): value is Quotes {
  return validQuotes(value, now) && QUOTE_KEYS.every(key => referenceAge(value[key], now) <= 7);
}
export function quoteStatus(quote: Quote, origin: "snapshot" | "fallback", freshness: "fresh" | "stale" | "unknown", now = Date.now()) {
  if (origin === "fallback") return "fallback";
  return freshness !== "fresh" || referenceAge(quote, now) > 4 ? "stale" : "fresh";
}
export function quoteLabel(status: ReturnType<typeof quoteStatus>, locale: string) {
  const labels = { fresh: ["SNAPSHOT DIÁRIO", "DAILY SNAPSHOT"], stale: ["SNAPSHOT DEFASADO", "STALE SNAPSHOT"], fallback: ["RESERVA", "FALLBACK"] };
  return labels[status][locale === "pt" ? 0 : 1];
}
