import { readFile, writeFile, rename, mkdir, rm } from "node:fs/promises";
import path from "node:path";
import { readFred } from "./fred-series.mjs";
import { validQuotes, validQuote, validDatedQuote, referenceAge, DAY_MS, QUOTE_LIMITS } from "../src/lib/quotes.ts";

const BCB = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.10813/dados/ultimos/10?formato=json";
const OLINDA = "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/CotacaoDolarPeriodo(dataInicial=@dataInicial,dataFinalCotacao=@dataFinalCotacao)";
const SOURCE = "EIA via FRED; BCB PTAX Compra";
const SOURCE_URL = "https://fred.stlouisfed.org/";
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
function parseOlinda(json) {
  if (!Array.isArray(json?.value)) throw new Error("Invalid Olinda series");
  return latestQuote(json.value.map(row => ({
    date: String(row.dataHoraCotacao).slice(0,10),
    value: Number(row.cotacaoCompra),
  })));
}
function olindaUrl(now) {
  const date = ms => new Date(ms).toISOString().slice(0,10).split("-").map((v,i,a)=>a[[1,2,0][i]]).join("-");
  return OLINDA + "?@dataInicial='" + date(now-21*DAY_MS) + "'&@dataFinalCotacao='" + date(now) + "'&$format=json";
}
function requireRecent(key, quote, now) {
  if (!validDatedQuote(quote, now) || referenceAge(quote, now) > QUOTE_LIMITS[key].publication) throw new Error("Invalid or old observation");
  return quote;
}
async function attempt(label, fn) {
  const started = Date.now();
  try {
    const result = await fn();
    console.log("OK quotes " + label + " " + (Date.now()-started) + "ms");
    return result;
  } catch (error) {
    console.warn("FAIL quotes " + label + " " + (Date.now()-started) + "ms: " + error.message);
    throw error;
  }
}
async function retry(label, fn, wait) {
  try { return await attempt(label + " #1", fn); }
  catch { await wait(); return attempt(label + " #2", fn); }
}
export async function collectPtax(fetchJson, now, wait = () => new Promise(resolve => setTimeout(resolve, 1500))) {
  try {
    return await retry("ptax Olinda", async () => ({
      ...requireRecent("ptax", parseOlinda(await fetchJson(olindaUrl(now), 30000)), now), source: "BCB Olinda PTAX"
    }), wait);
  } catch {
    return retry("ptax SGS 10813", async () => ({
      ...requireRecent("ptax", parsePtax(await fetchJson(BCB, 30000)), now), source: "BCB SGS 10813"
    }), wait);
  }
}
function collectOil(key, id, fetchText, now) {
  const from = new Date(now - 21 * DAY_MS).toISOString().slice(0,10);
  return attempt(key + " " + id, async () => ({
    ...requireRecent(key, latestQuote(await readFred(id, from, url => fetchText(url, 60000))), now), source: "EIA / FRED " + id
  }));
}
async function collect(fetchText, fetchJson, now, wait) {
  const keys = ["brent","wti","ptax"];
  const results = await Promise.allSettled([
    collectOil("brent","DCOILBRENTEU",fetchText,now),
    collectOil("wti","DCOILWTICO",fetchText,now),
    collectPtax(fetchJson,now,wait)
  ]);
  return Object.fromEntries(results.flatMap((result,i) => result.status === "fulfilled" ? [[keys[i],result.value]] : []));
}
export function validatePublication(payload, now = Date.now()) {
  if (!payload || typeof payload.updatedAt !== "string") return false;
  const timestamp = Date.parse(payload.updatedAt);
  return Number.isFinite(timestamp) && timestamp <= now && validQuotes(payload.data, now)
    && payload.source === SOURCE && payload.sourceUrl === SOURCE_URL;
}
async function previousQuotes(target, now) {
  try {
    const payload = JSON.parse(await readFile(target,"utf8"));
    return validQuotes(payload.data,now) ? payload.data : {};
  } catch { return {}; }
}
async function writeAtomic(target, payload) {
  const temp = target + ".tmp";
  try {
    await writeFile(temp, JSON.stringify(payload));
    await rename(temp, target);
  } finally { await rm(temp, { force: true }); }
}
export async function fetchQuotes(outDir, fetchText, fetchJson, now = Date.now(), wait) {
  const collected = await collect(fetchText, fetchJson, now, wait);
  if (!Object.keys(collected).length) throw new Error("All quote sources failed");
  const target = path.join(outDir, "quotes.json");
  const previous = await previousQuotes(target, now);
  const data = { ...previous, ...collected };
  const payload = { updatedAt: new Date(now).toISOString(), source: SOURCE, sourceUrl: SOURCE_URL, data };
  if (!validatePublication(payload, now)) throw new Error("Quotes publication gate rejected candidate");
  await mkdir(outDir, { recursive: true });
  await writeAtomic(target, payload);
}
export async function validateQuotesFile(file, now = Date.now()) {
  return validatePublication(JSON.parse(await readFile(file, "utf8")), now);
}
