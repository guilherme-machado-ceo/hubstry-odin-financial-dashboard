// ODIN — consistência do Panda Bond soberano com a Ed. 019 do ODIN News (sem rede).
// Confere: manchetes PT/EN aprovadas no banner exibido e no i18n; evento de
// 08/12/2026 como "anunciado, não executado", com fonte primária e link ODIN;
// preservação do evento histórico de 30/06; ausência do texto antigo (CNY 6 bi).
import { build } from "esbuild";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";

const root = process.cwd();
let failures = 0;
const assert = (c, m) => { if (!c) { failures += 1; console.error("FALHA:", m); } };
const entry = `
export { contextBanner } from "@/data/goldOilData";
export { PANDA_BOND_EVENTS } from "@/data/pandaBondsData";
`;
const outdir = path.join(root, "node_modules/.cache/odin-panda");
await mkdir(outdir, { recursive: true });
await build({ stdin: { contents: entry, resolveDir: root, loader: "ts" }, bundle: true, format: "esm", platform: "node",
  outfile: path.join(outdir, "bundle.mjs"), alias: { "@": path.join(root, "src") }, logLevel: "error" });
const m = await import(pathToFileURL(path.join(outdir, "bundle.mjs")).href);
const HPT = "Brasil anuncia estreia em Panda Bonds, com oferta de até RMB 5 bilhões";
const HEN = "Brazil announces Panda Bond debut with offering of up to RMB 5 billion";
const FAZ = "https://www.gov.br/fazenda/pt-br/assuntos/noticias/2026/dezembro/brasil-anuncia-emissao-de-titulos-no-mercado-domestico-chines";
const ODIN = "https://odin.hubstry.dev/edicoes/odin-ed019-panda-bonds.html";

const b = m.contextBanner;
assert(b.headlinePt === HPT && b.headline === HEN, "banner exibido sem as manchetes aprovadas");
assert(b.sourceUrl === FAZ, "banner sem a fonte primária da Fazenda");
assert(/NÃO foi executada/.test(b.summaryPt) && /NOT yet executed/.test(b.summary), "banner deve dizer que a oferta não foi executada");

const evs = m.PANDA_BOND_EVENTS;
const dec = evs.find((e) => e.id === "brazil-offer-dec-2026");
assert(dec, "evento de 08/12/2026 ausente");
if (dec) {
  assert(dec.date === "2026-12-08" && dec.status === "planned", "evento de 08/12 deve ser 'planned' (anunciado, não executado)");
  assert(dec.amountCnyBn === 5, "montante máximo deve ser RMB 5 bilhões");
  assert(dec.sourceUrl === FAZ && dec.odinUrl === ODIN, "evento de 08/12 sem fonte primária ou link da Ed. 019");
  assert(dec.titlePt === HPT && dec.titleEn === HEN, "títulos do evento diferentes das manchetes aprovadas");
  assert(/10\/12\/2026/.test(dec.detailPt) && /17\/12\/2026/.test(dec.detailPt), "cronograma ausente no detalhe PT");
  assert(/escala local/.test(dec.detailPt) && /local scale/.test(dec.detailEn), "rating sem a ressalva de escala local");
}
const loi = evs.find((e) => e.id === "brazil-loi");
assert(loi && loi.date === "2026-06-25" && loi.status === "planned", "evento histórico de 25/06/2026 (carta de intenções) deve ser preservado");
assert(!evs.some((e) => e.issuer.startsWith("Brasil") && e.status === "issued"), "nenhum evento soberano do Brasil pode constar como emitido");
assert(evs.every((e) => /^https:\/\//.test(e.sourceUrl) && /^\d{4}-\d{2}-\d{2}$/.test(e.verifiedAt)), "todo evento precisa de URL https e data de verificação");

const { readFile } = await import("node:fs/promises");
const src = (await readFile(path.join(root, "src/i18n/index.ts"), "utf8")) + (await readFile(path.join(root, "src/data/goldOilData.ts"), "utf8"));
assert(!/CNY 6 bilh|CNY 6 Billion|Junho 2025|June 2025/.test(src), "texto antigo (CNY 6 bi / 2025) ainda presente");
assert(src.includes(HPT) && src.includes(HEN), "manchetes aprovadas ausentes do i18n");

if (failures) { console.error(`panda-ed019: ${failures} falha(s)`); process.exit(1); }
console.log("ODIN panda-ed019: PASS — banner e tracker consistentes com a Ed. 019 (anunciado, não executado)");
