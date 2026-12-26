// ODIN — teste da seção Agro, sem rede e sem LLM. Confere, em PT e EN:
//  1. o arquivo publicado e o formato antigo aparecem com o aviso de série encerrada;
//  2. uma safra nova nunca muda a data da vegetação antiga, na tela nem na exportação;
//  3. indisponibilidade de cada fonte e de ambas;
//  4. satélite, produto e resolução na tela e na exportação.
import { build } from "esbuild";
import { mkdir, readFile } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";

const root = process.cwd();
let failures = 0;
const assert = (c, m) => { if (!c) { failures += 1; console.error("FALHA:", m); } };

const entry = `
import { renderToStaticMarkup } from "react-dom/server";
import { createElement } from "react";
import { AgroPanels } from "@/components/AgroSection";
export { parseAgro } from "@/lib/agro";
export const render = (view, locale) => renderToStaticMarkup(createElement(AgroPanels, { view, locale }));
`;
const outdir = path.join(root, "node_modules/.cache/odin-agro");
await mkdir(outdir, { recursive: true });
await build({
  stdin: { contents: entry, resolveDir: root, loader: "ts" },
  bundle: true, format: "esm", platform: "node", outfile: path.join(outdir, "bundle.mjs"),
  jsx: "automatic", loader: { ".tsx": "tsx", ".ts": "ts" },
  alias: { "@": path.join(root, "src") }, logLevel: "error",
  define: { "import.meta.env.BASE_URL": '"/"' },
  external: ["react", "react-dom", "react-dom/server", "lucide-react", "html2canvas", "jspdf"],
});
const { parseAgro, render } = await import(pathToFileURL(path.join(outdir, "bundle.mjs")).href);

const published = JSON.parse(await readFile(path.join(root, "public/data/agro.json"), "utf8"));
const { retrievedAt: _dates, ...rest } = published;
const legacy = { ...rest, generatedAt: "2026-12-23T17:56:56Z", sources: { lspa: { url: published.sources.lspa.url }, ndvi: { url: published.sources.ndvi.url } } };
const NEW = "2027-01-18T10:50:00Z";
const snapshot = (lspa, ndvi) => ({
  ...legacy, generatedAt: NEW, retrievedAt: { lspa: lspa === "ok" ? NEW : legacy.generatedAt, ndvi: ndvi === "ok" ? NEW : legacy.generatedAt },
  sources: { lspa: { ...legacy.sources.lspa, status: lspa }, ndvi: { ...legacy.sources.ndvi, status: ndvi } },
});
const panels = (json, locale) => {
  const html = render(parseAgro(json), locale);
  assert(!/undefined|NaN|Invalid Date/.test(html), `texto inválido em ${locale}`);
  const cut = html.indexOf("data-agro-vegetation");
  return { harvest: html.slice(0, cut), vegetation: html.slice(cut) };
};
const has = (html, text, label) => assert(html.includes(text), `${label}: falta "${text}"`);
const lacks = (html, text, label) => assert(!html.includes(text), `${label}: não deveria ter "${text}"`);

for (const [name, json] of [["publicado", published], ["antigo", legacy]]) {
  const pt = panels(json, "pt").vegetation;
  has(pt, "Série encerrada. O satélite Terra (NASA) parou de observar em 01/12/2026", name);
  has(pt, "Satélite Terra · MODIS · MOD13Q1 v061 · 250 m", name);
  has(panels(json, "en").vegetation, "Series ended. NASA&#x27;s Terra satellite stopped observing on Dec 01, 2026", name);
}

{ // só o satélite fora do ar: safra nova, vegetação antiga
  const json = snapshot("ok", "unavailable");
  const { harvest, vegetation } = panels(json, "pt");
  has(harvest, "consulta de 18/01/2027", "safra nova");
  lacks(harvest, "não respondeu", "safra nova");
  has(vegetation, "NASA/ORNL DAAC não respondeu na última tentativa. Mantidos os dados da consulta de 23/12/2026", "vegetação antiga");
  has(vegetation, "iniciada em 17/11/2026", "vegetação antiga");
  lacks(vegetation, "2027", "vegetação antiga");
  lacks(panels(json, "en").vegetation, "2027", "vegetação antiga EN");
  const exported = JSON.parse(JSON.stringify(parseAgro(json)));
  lacks(JSON.stringify(exported.vegetation), "2027", "exportação");
  const v = exported.vegetation;
  assert(v.satellite === "Terra" && v.product === "MOD13Q1 v061" && v.resolutionM === 250 && v.seriesEndedAt === "2026-12-01", "exportação sem identificação");
  assert(exported.harvest.retrievedAt === NEW && v.retrievedAt === legacy.generatedAt, "exportação sem data por fonte");
}
{ // só o IBGE fora do ar
  const { harvest, vegetation } = panels(snapshot("unavailable", "ok"), "en");
  has(harvest, "IBGE did not respond on the last attempt. Showing data retrieved on Dec 23, 2026", "IBGE fora");
  lacks(vegetation, "did not respond", "IBGE fora");
}
{ // ambas com aviso; satélite nunca coletado; arquivo vazio
  const both = panels(snapshot("unavailable", "unavailable"), "pt");
  has(both.harvest, "IBGE não respondeu", "ambas fora");
  has(both.vegetation, "NASA/ORNL DAAC não respondeu", "ambas fora");
  const never = { ...snapshot("ok", "unavailable"), ndvi: [], retrievedAt: { lspa: NEW, ndvi: null } };
  has(panels(never, "pt").vegetation, "ainda não há consulta anterior", "nunca coletado");
  let refused = false;
  try { parseAgro({ ...legacy, lspa: [], ndvi: [] }); } catch { refused = true; }
  assert(refused, "arquivo vazio deveria ser recusado");
}
{ // o que o coletor grava no próprio arquivo tem prioridade sobre o padrão da tela
  const other = snapshot("ok", "ok");
  Object.assign(other.sources.ndvi, { satellite: "X", sensor: "Y", product: "Z", resolutionM: 500, compositeDays: 16 });
  const html = panels(other, "pt").vegetation;
  has(html, "Satélite X · Y · Z · 500 m", "outro produto");
  lacks(html, "Série encerrada", "outro produto");
}

if (failures) { console.error(`${failures} falha(s)`); process.exit(1); }
console.log("Agro: fontes independentes, datas próprias, série encerrada e exportação conferidas em PT e EN.");
