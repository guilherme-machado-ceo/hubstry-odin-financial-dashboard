// ODIN — teste da seção de chuva (CL-01), sem rede e sem LLM.
// Confere que:
//  1. sem snapshot (antes do bootstrap, fetch 404) ou com snapshot inválido,
//     a seção não renderiza nada (CL01-R06);
//  2. a janela do gráfico tem 24 meses-CALENDÁRIO consecutivos e preserva
//     meses inválidos como null, sem pular lacunas (CL01-R04);
//  3. anomalia negativa e anomPct null (normal zero) passam intactos.
import { build } from "esbuild";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";

const root = process.cwd();
let failures = 0;
const assert = (c, m) => { if (!c) { failures += 1; console.error("FALHA:", m); } };

const entry = `
import { renderToStaticMarkup } from "react-dom/server";
import { createElement } from "react";
import RainfallSection from "@/components/RainfallSection";
export { isRainSnapshot, lastCalendarMonths } from "@/data/rainfall";
export function renderEmpty() { return renderToStaticMarkup(createElement(RainfallSection)); }
`;
const outdir = path.join(root, "node_modules/.cache/odin-rainfall");
await mkdir(outdir, { recursive: true });
await build({
  stdin: { contents: entry, resolveDir: root, loader: "ts" },
  bundle: true, format: "esm", platform: "node", outfile: path.join(outdir, "bundle.mjs"),
  jsx: "automatic", loader: { ".tsx": "tsx", ".ts": "ts" },
  alias: { "@": path.join(root, "src") }, logLevel: "error",
  define: { "import.meta.env.BASE_URL": '"/"' },
  external: ["react", "react-dom", "react-dom/server", "lucide-react", "recharts"],
});
const m = await import(pathToFileURL(path.join(outdir, "bundle.mjs")).href);

// Snapshot sintético: série 1991-01..2025-12 (420 meses)
const N = 420;
const normal = Array.from({ length: 12 }, (_, i) => ({ m: i + 1, mm: i === 6 ? 0 : 100, yearsValid: 30 }));
const p = Array.from({ length: N }, () => 100);
const anom = p.map(() => 0);
const anomPct = p.map((_, i) => (i % 12 === 6 ? null : 0));
p[N - 3] = null; anom[N - 3] = null; anomPct[N - 3] = null;          // out/2025 sem dado completo
p[N - 2] = 40; anom[N - 2] = -60; anomPct[N - 2] = -60;              // nov/2025 negativa
const snap = {
  schemaVersion: 1, generatedAt: "x", dataset: {}, library: {}, method: {}, disclaimer: { pt: "", en: "" }, attribution: "",
  scope: { uf: "RJ", seriesStart: "1991-01", seriesEnd: "2025-12", networks: [], stationsEvaluated: 2, dailyStationsEvaluated: 1, stationsEligible: 1 },
  stations: [{ code: "X", name: "X", network: null, responsible: null, lat: null, lon: null, monthsValid: N - 1, normal, p, anom, anomPct }],
};

// 1. Bootstrap e arquivo inválido
assert(m.renderEmpty() === "", "sem snapshot a seção deveria renderizar vazio");
for (const bad of [undefined, null, {}, { schemaVersion: 1, scope: snap.scope, stations: [] }, "Not Found"]) {
  assert(!m.isRainSnapshot(bad), `snapshot inválido aceito: ${JSON.stringify(bad)}`);
}
const short = structuredClone(snap); short.stations[0].p = p.slice(1);
assert(!m.isRainSnapshot(short), "série com tamanho errado aceita");
assert(m.isRainSnapshot(snap), "snapshot válido recusado");

// 2. Janela de 24 meses-calendário com lacunas preservadas
const w = m.lastCalendarMonths(snap, snap.stations[0], 24);
assert(w.length === 24, `janela com ${w.length} meses`);
assert(w[0].ym === "2024-01" && w[23].ym === "2025-12", `janela ${w[0]?.ym}..${w[23]?.ym}`);
for (let i = 1; i < w.length; i += 1) {
  const [y0, m0] = w[i - 1].ym.split("-").map(Number); const [y1, m1] = w[i].ym.split("-").map(Number);
  assert((y1 * 12 + m1) - (y0 * 12 + m0) === 1, `meses não consecutivos: ${w[i - 1].ym} → ${w[i].ym}`);
}
const oct = w.find((x) => x.ym === "2025-10");
assert(oct && oct.p === null && oct.anom === null && oct.anomPct === null, "mês inválido deveria ficar null");

// 3. Negativa e normal zero
const nov = w.find((x) => x.ym === "2025-11");
assert(nov && nov.anom === -60 && nov.anomPct === -60, "anomalia negativa alterada");
const jul = w.find((x) => x.ym === "2025-07");
assert(jul && jul.normal === 0 && jul.anomPct === null, "normal zero deveria ter anomPct null");

if (failures) { console.error(`rainfall-ui: ${failures} falha(s)`); process.exit(1); }
console.log("ODIN rainfall-ui: PASS — bootstrap, janela de 24 meses-calendário, lacunas e anomalias");
