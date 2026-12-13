import { readFile, writeFile, rename, mkdir, rm } from "node:fs/promises";
import path from "node:path";
import { readFred } from "./fred-series.mjs";
import { publishableQuotes, validQuote, DAY_MS } from "../src/lib/quotes.ts";

const BCB = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.10813/dados/ultimos/10?formato=json";
export function latestQuote(rows) {
  const latest = rows.filter(validQuote).sort((a,b) => b.date.localeCompare(a.date))[0];
  if (!latest) throw new Error("No valid observation");
  return latest;
}
export function parsePtax(rows) {
  if (!Array.isArray(rows)) throw new Error("Invalid PTAX series");
  return latestQuote(rows.map(row => ({
    date: String(row.data).split("/").reverse().join("-"),
    value: Number(row.valor),
  })));
}
export function validatePublication(payload, now = Date.now()) {
  if (!payload || typeof payload.updatedAt !== "string") return false;
  const timestamp = Date.parse(payload.updatedAt);
  return Number.isFinite(timestamp) && timestamp <= now && publishableQuotes(payload.data, now)
    && payload.source === "EIA via FRED; BCB SGS 10813"
    && payload.sourceUrl === "https://fred.stlouisfed.org/";
}
async function collect(fetchText, fetchJson, now) {
  const from = new Date(now - 21 * DAY_MS).toISOString().slice(0,10);
  const brent = latestQuote(await readFred("DCOILBRENTEU", from, fetchText));
  const wti = latestQuote(await readFred("DCOILWTICO", from, fetchText));
  const ptax = parsePtax(await fetchJson(BCB));
  return { updatedAt: new Date(now).toISOString(), source: "EIA via FRED; BCB SGS 10813",
    sourceUrl: "https://fred.stlouisfed.org/", data: { brent, wti, ptax } };
}
export async function fetchQuotes(outDir, fetchText, fetchJson, now = Date.now()) {
  const payload = await collect(fetchText, fetchJson, now);
  if (!validatePublication(payload, now)) throw new Error("Quotes publication gate rejected candidate");
  await mkdir(outDir, { recursive: true });
  const target = path.join(outDir, "quotes.json");
  const temp = target + ".tmp";
  try {
    await writeFile(temp, JSON.stringify(payload));
    await rename(temp, target);
  } finally { await rm(temp, { force: true }); }
}
export async function validateQuotesFile(file, now = Date.now()) {
  return validatePublication(JSON.parse(await readFile(file, "utf8")), now);
}
