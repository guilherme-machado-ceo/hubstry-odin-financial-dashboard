// ODIN — carbono tokenizado (issue #94), sem rede.
// Cobre: os quatro nomes que a busca antiga trazia, valor positivo, zero, ausência de
// valor, protocolo fora da lista e API indisponível, na coleta, na tela e na exportação;
// formato do arquivo (id, slug, status) e procedência durante o carregamento.
import { build } from "esbuild";
import { spawnSync } from "node:child_process";
import { mkdir, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { pathToFileURL } from "node:url";

const root = process.cwd();
let failures = 0;
const assert = (c, m) => { if (!c) { failures += 1; console.error("FALHA:", m); } };
const throws = (f) => { try { f(); return false; } catch { return true; } };

const outdir = path.join(root, "node_modules/.cache/odin-carbon");
await mkdir(outdir, { recursive: true });
await build({
  stdin: { resolveDir: root, loader: "ts", contents: `
import { renderToStaticMarkup } from "react-dom/server";
import { createElement } from "react";
import TokenizedCarbon from "@/components/TokenizedCarbon";
import BlockchainProvenance from "@/components/BlockchainProvenance";
import { setLocale } from "@/i18n";
export { pendingOrigin, settledOrigin, exportWhenSettled } from "@/lib/dataOrigin";
export { FALLBACK_DATE } from "@/data/blockchainData";
export { selectTokenizedCarbon, onlyCarbonProtocols } from "@/lib/tokenizedCarbon";
export { validRwa } from "@/lib/snapshotValidators";
export function renderBadges(origins, locale) {
  setLocale(locale);
  return renderToStaticMarkup(createElement(BlockchainProvenance, { origins }));
}
export function render(rows, origin, locale) {
  setLocale(locale);
  return renderToStaticMarkup(createElement(TokenizedCarbon, { rows, origin, format: (v) => "$" + v }));
}` },
  bundle: true, format: "esm", platform: "node", outfile: path.join(outdir, "bundle.mjs"), jsx: "automatic",
  alias: { "@": path.join(root, "src") }, logLevel: "error", external: ["react", "react-dom", "react-dom/server"],
  define: { "import.meta.env.BASE_URL": '""' },
});
const { selectTokenizedCarbon, onlyCarbonProtocols, validRwa, render, renderBadges, pendingOrigin, settledOrigin, exportWhenSettled, FALLBACK_DATE } = await import(pathToFileURL(path.join(outdir, "bundle.mjs")).href);

// Valores de Toucan e KlimaDAO: reserva do painel, de 19/07/2026. Os ids de fora da lista não são usados pela regra.
const toucan = { id: "1953", slug: "toucan-protocol", name: "Toucan Protocol", category: "RWA", tvl: 531187.52 };
const klima = { id: "781", slug: "klimadao", name: "KlimaDAO", category: "RWA", tvl: 12302.29 };
const others = [{ id: "a", slug: "atmossoft", name: "AtmosSoft", category: "Gaming", tvl: 0 }, { id: "b", slug: "moss-genomics", name: "Moss Genomics", category: "CeDeFi", tvl: null }];
const pick = (...p) => Object.fromEntries(selectTokenizedCarbon([...others, ...p]).map((r) => [r.name, r]));

// ── Seleção ──
const ok = pick(toucan, klima);
assert(Object.keys(ok).sort().join() === "KlimaDAO,Toucan Protocol", "só Toucan Protocol e KlimaDAO podem entrar");
assert(ok["Toucan Protocol"].tvlUsd === 531187.52 && ok["Toucan Protocol"].status === "reported", "valor positivo perdido");
const zero = pick(toucan, { ...klima, tvl: 0 }).KlimaDAO;
assert(zero.tvlUsd === 0 && zero.status === "reported", "zero deve continuar sendo valor");
for (const tvl of [null, undefined]) {
  const r = pick(toucan, { ...klima, tvl }).KlimaDAO;
  assert(r.tvlUsd === null && r.status === "no_value", "ausência não pode virar zero");
}
assert(pick(toucan).KlimaDAO.status === "not_listed", "protocolo fora da lista deve ser sinalizado");
assert(pick(toucan, { ...klima, name: "Klima Protocol" }).KlimaDAO.tvlUsd === 12302.29, "mudança de nome não pode derrubar o id");
for (const bad of [{ tvl: "10" }, { tvl: -1 }, { tvl: NaN }, { slug: "outro" }]) assert(throws(() => pick(toucan, { ...klima, ...bad })), `resposta inválida aceita: ${JSON.stringify(bad)}`);

assert(throws(() => pick(toucan, klima, klima)), "id duplicado na resposta da API foi aceito");

// ── Snapshot antigo: tela e exportação usam a mesma lista já filtrada ──
const legacy = [toucan, klima, ...others].map((p) => ({ name: p.name, tvlUsd: p.tvl, category: p.category }));
assert(onlyCarbonProtocols(legacy).map((r) => r.name).join() === "Toucan Protocol,KlimaDAO", "snapshot antigo ainda exporta itens errados");
const hook = await readFile(path.join(root, "src/lib/useBlockchainData.ts"), "utf8");
assert(/tokenizedCarbon: onlyCarbonProtocols\(res\.data\.tokenizedCarbon\)/.test(hook), "a leitura do snapshot deixou de filtrar");
const rwa = [{ name: "RWA", tvlUsd: 10, chains: ["Ethereum"], category: "RWA" }];
assert(validRwa({ rwa, tokenizedCarbon: Object.values(ok) }) && validRwa({ rwa, tokenizedCarbon: legacy }), "validador recusa formato novo ou antigo");

const accepts = (...carbon) => validRwa({ rwa, tokenizedCarbon: carbon });
const { "Toucan Protocol": rowT, KlimaDAO: rowK } = ok;
const noValue = { ...rowK, tvlUsd: null, status: "no_value" };
assert(accepts(rowT, { ...rowK, tvlUsd: 0 }) && accepts(rowT, noValue) && accepts(rowT, { ...noValue, status: "not_listed" }), "validador recusa estado legítimo");
const refused = {
  "id duplicado": [rowT, rowT],
  "slug de outro protocolo": [rowT, { ...rowK, slug: rowT.slug }],
  "id desconhecido": [rowT, { ...rowK, id: "9999" }],
  "reported sem valor": [rowT, { ...rowK, tvlUsd: null }],
  "no_value com valor": [rowT, { ...noValue, tvlUsd: 10 }],
  "no_value com zero": [rowT, { ...noValue, tvlUsd: 0 }],
  "not_listed com valor": [rowT, { ...rowK, status: "not_listed" }],
  "status desconhecido": [rowT, { ...rowK, status: "ok" }],
  "formato parcial, sem status": [rowT, { ...rowK, status: undefined }],
  "formato parcial, só com id": [{ name: "KlimaDAO", tvlUsd: 1, category: "RWA", id: "781" }],
};
for (const [name, carbon] of Object.entries(refused)) assert(!accepts(...carbon), `validador aceita ${name}`);

// ── Procedência durante o carregamento e nos valores de reserva ──
const pending = pendingOrigin(FALLBACK_DATE);
const done = settledOrigin({ data: {}, origin: "snapshot", freshness: "fresh", updatedAt: "2026-12-25T13:37:41.195Z" }, FALLBACK_DATE);
const fell = settledOrigin({ data: {}, origin: "fallback", freshness: "unknown", updatedAt: null }, FALLBACK_DATE);
assert(FALLBACK_DATE === "2026-07-19" && pending.origin === "fallback" && pending.referenceDate === FALLBACK_DATE, "procedência inicial sem identificação da reserva");
for (const key of ["crypto", "stablecoins", "RWA"]) {
  const origins = { crypto: done, stablecoins: done, RWA: done, [key]: pending };
  assert(exportWhenSettled({ a: 1 }, origins) === undefined, `exportação liberada com ${key} em carregamento`);
}
const exported = exportWhenSettled({ a: 1 }, { crypto: done, stablecoins: done, RWA: fell });
assert(exported?.a === 1 && exported.provenance.RWA.origin === "fallback" && exported.provenance.RWA.referenceDate === FALLBACK_DATE, "reserva exportada sem data de referência");
assert(!("referenceDate" in exported.provenance.crypto) && !("loading" in exported.provenance.RWA), "procedência final com campo indevido");
assert(/RWA: RESERVA — 19\/07\/2026/.test(renderBadges({ crypto: done, stablecoins: done, RWA: fell }, "pt")), "selo de reserva sem data");
const section = await readFile(path.join(root, "src/components/BlockchainSection.tsx"), "utf8");
assert(/exportWhenSettled\(/.test(section) && ["crypto", "stablecoins", "RWA"].every((k) => hook.includes(`${k}: pendingOrigin(FALLBACK_DATE)`)), "a seção deixou de usar a procedência inicial");

// ── Tela ──
const fresh = { origin: "snapshot", freshness: "fresh", updatedAt: "2026-12-25T13:37:41.195Z" };
const mixed = selectTokenizedCarbon([{ ...toucan, tvl: 0 }, { ...klima, tvl: null }]);
assert(/\$0</.test(render(mixed, fresh, "pt")) && /sem valor publicado/.test(render(mixed, fresh, "pt")), "tela não distingue zero de ausência");
assert(/no value published/.test(render(mixed, fresh, "en")), "aviso em inglês ausente");
assert(/fora da lista/.test(render(selectTokenizedCarbon([toucan]), fresh, "pt")), "tela não sinaliza protocolo fora da lista");
assert(/Coleta atrasada/.test(render(Object.values(ok), { ...fresh, freshness: "stale" }, "pt")), "tela não avisa coleta atrasada");
assert(render(Object.values(ok), pending, "pt") === "", "bloco não pode exibir valores durante o carregamento");
const failed = render(Object.values(ok), { origin: "fallback", freshness: "unknown", updatedAt: null }, "pt");
assert(/falha ao carregar/.test(failed) && !/\$/.test(failed), "falha de leitura não pode exibir número de reserva");

// ── Coleta de ponta a ponta, com a rede substituída ──
async function collect(protocolsResponse) {
  const dir = await mkdtemp(path.join(tmpdir(), "odin-carbon-"));
  const file = path.join(dir, "public/data/rwa-protocols.json");
  await mkdir(path.dirname(file), { recursive: true });
  await writeFile(file, "ANTERIOR");
  await writeFile(path.join(dir, "rede.mjs"), `globalThis.fetch = async (u) => { if (String(u) === "https://api.llama.fi/protocols") { ${protocolsResponse} } throw new Error("fetch failed"); };`);
  const r = spawnSync(process.execPath, ["--experimental-strip-types", "--import", pathToFileURL(path.join(dir, "rede.mjs")).href, path.join(root, "scripts/fetch-data.mjs")], { cwd: dir, encoding: "utf8" });
  const text = await readFile(file, "utf8");
  await rm(dir, { recursive: true, force: true });
  return { text, log: r.stdout + r.stderr };
}
const good = await collect(`return Response.json(${JSON.stringify([...others, toucan, { ...klima, tvl: 0 }])});`);
assert(!/AtmosSoft|Moss Genomics/.test(good.text), "arquivo coletado ainda contém itens errados");
assert(good.text !== "ANTERIOR" && JSON.parse(good.text).data.tokenizedCarbon[1].tvlUsd === 0, "coleta não gravou o zero");
for (const [name, response] of [["HTTP 503", 'return new Response("", { status: 503 });'], ["sem rede", 'throw new Error("fetch failed");'], ["formato inesperado", "return Response.json({});"]]) {
  const r = await collect(response);
  assert(r.text === "ANTERIOR" && /SKIP rwa-protocols/.test(r.log), `${name}: o arquivo anterior deveria ser mantido, com registro da falha`);
}

if (failures) { console.error(`tokenized-carbon: ${failures} falha(s)`); process.exit(1); }
console.log("ODIN tokenized-carbon: PASS — ids 1953 e 781; zero, ausência, atraso e falha distintos na coleta, na tela e na exportação");
