function obj(v: unknown): v is Record<string, unknown> {
  return !!v && typeof v === "object" && !Array.isArray(v);
}
function num(v: unknown): v is number {
  return typeof v === "number" && Number.isFinite(v) && v >= 0;
}
function str(v: unknown): v is string {
  return typeof v === "string" && v.length > 0;
}
function rows(v: unknown, check: (row: Record<string, unknown>) => boolean): boolean {
  return Array.isArray(v) && v.length > 0 && v.every(row => obj(row) && check(row));
}
function cryptoRow(a: Record<string, unknown>): boolean {
  return str(a.id) && str(a.name) && str(a.symbol) && num(a.priceUsd);
}
function stableRow(a: Record<string, unknown>): boolean {
  return str(a.name) && str(a.symbol) && num(a.mcapUsd);
}
function chains(v: unknown): boolean {
  return Array.isArray(v) && v.every(str);
}
function rwaRow(a: Record<string, unknown>): boolean {
  return str(a.name) && num(a.tvlUsd) && chains(a.chains) && str(a.category);
}
function carbonRow(a: Record<string, unknown>): boolean {
  return str(a.name) && (a.tvlUsd === null || num(a.tvlUsd)) && (a.category === null || str(a.category));
}
export function validCrypto(v: unknown): boolean {
  return obj(v) && rows(v.assets, cryptoRow);
}
export function validStables(v: unknown): boolean {
  return obj(v) && num(v.totalMcapUsd) && rows(v.assets, stableRow);
}
export function validRwa(v: unknown): boolean {
  return obj(v) && rows(v.rwa, rwaRow) && rows(v.tokenizedCarbon, carbonRow);
}
function finite(v: unknown): v is number {
  return typeof v === "number" && Number.isFinite(v);
}
function point(v: unknown): boolean {
  return Array.isArray(v) && v.length === 2 && v.every(finite);
}
function owidRow(v: Record<string, unknown>): boolean {
  if (typeof v.code !== "string" || typeof v.country !== "string") return false;
  return Array.isArray(v.points) && v.points.length > 0 && v.points.every(point);
}
export function validOwid(v: unknown): boolean {
  return obj(v) && rows(v.series, owidRow);
}
export function numericSeries(v: unknown): v is number[] {
  return Array.isArray(v) && v.length > 0 && v.every(finite);
}
export function validArchiveSeries(temps: unknown, precips: unknown): boolean {
  if (!numericSeries(temps)) return false;
  if (!numericSeries(precips)) return false;
  return temps.length === precips.length;
}
