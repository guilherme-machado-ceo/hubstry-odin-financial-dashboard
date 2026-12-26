// ODIN — consistência do Panda Bond soberano com o resultado oficial (sem rede).
// Confere: manchetes PT/EN no banner e no i18n; emissão de 10/12/2026 com volume
// e cupom por série; etapas anteriores preservadas como históricas; ausência de
// textos que tratem a emissão como pendente.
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
const HPT = "Brasil estreia em Panda Bonds e capta RMB 4,5 bilhões na China";
const HEN = "Brazil debuts in Panda Bonds, raising RMB 4.5 billion in China";
const RESULT = "https://agenciagov.ebc.com.br/noticias/202612/brasil-anuncia-resultado-de-sua-primeira-emissao-no-mercado-domestico-chines-1";
const ODIN = "https://odin.hubstry.dev/edicoes/odin-ed019-panda-bonds.html";

const b = m.contextBanner;
assert(b.headlinePt === HPT && b.headline === HEN, "banner sem as manchetes do resultado");
assert(b.sourceUrl === RESULT, "banner sem o comunicado oficial do resultado");

const evs = m.PANDA_BOND_EVENTS;
const issued = evs.find((e) => e.id === "brazil-issue-dec-2026");
assert(issued, "emissão de 10/12/2026 ausente");
if (issued) {
  assert(issued.date === "2026-12-10" && issued.status === "issued", "emissão de 10/12 deve ser 'issued'");
  assert(issued.sourceUrl === RESULT && issued.odinUrl === ODIN, "emissão sem fonte oficial ou link da Ed. 019");
  const [t3, t5] = issued.tranches ?? [];
  assert(t3?.tenorYears === 3 && t3.amountCnyBn === 3.9 && t3.couponPct === 2.6 && t3.maturity === "2029-12-17", "série de 3 anos difere do comunicado");
  assert(t5?.tenorYears === 5 && t5.amountCnyBn === 0.6 && t5.couponPct === 2.99 && t5.maturity === "2031-12-17", "série de 5 anos difere do comunicado");
  assert(Math.abs(t3.amountCnyBn + t5.amountCnyBn - issued.amountCnyBn) < 1e-9 && issued.amountCnyBn === 4.5, "soma das séries difere do total");
}
for (const [id, date] of [["brazil-offer-dec-2026", "2026-12-08"], ["brazil-regular-borrower", "2026-08-05"], ["brazil-loi", "2026-06-25"]]) {
  const e = evs.find((x) => x.id === id);
  assert(e && e.date === date && e.status === "historic", `${id} deve ser preservado como histórico`);
}
assert(evs.every((e) => /^https:\/\//.test(e.sourceUrl) && /^\d{4}-\d{2}-\d{2}$/.test(e.verifiedAt)), "todo evento precisa de URL https e data de verificação");

const { readFile } = await import("node:fs/promises");
const files = ["src/i18n/index.ts", "src/data/goldOilData.ts", "src/data/pandaBondsData.ts", "src/data/lcBondsData.ts"];
const src = (await Promise.all(files.map((f) => readFile(path.join(root, f), "utf8")))).join("\n");
assert(!/CNY 6 bilh|CNY 6 Billion|Junho 2025|June 2025/.test(src), "texto antigo (CNY 6 bi / 2025) ainda presente");
assert(!/ainda n[ãa]o emitid|not yet issued|NÃO foi executada|NOT yet executed|ainda NÃO ocorreu|marca a ser superada/i.test(src), "texto ainda trata a emissão como pendente");
assert(src.split(HPT).length >= 4 && src.split(HEN).length >= 4, "manchetes ausentes do banner, do i18n ou do evento");

if (failures) { console.error(`panda-ed019: ${failures} falha(s)`); process.exit(1); }
console.log("ODIN panda-ed019: PASS — banner e tracker consistentes com o resultado oficial de 10/12/2026");
