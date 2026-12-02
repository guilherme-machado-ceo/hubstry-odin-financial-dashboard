// ============================================================
// ODIN — Agro: safra (IBGE/LSPA) e vigor da vegetação (NASA MODIS NDVI)
// Lê public/data/agro.json, gravado 1x/semana pelo workflow agro.yml.
// Dados abertos, sem chave e sem IA: cada número vem da fonte oficial.
// ============================================================
import { useEffect, useState } from "react";
import { Wheat, Satellite, ExternalLink } from "lucide-react";
import { getLocale, subscribe } from "@/i18n";

interface LspaProduct {
  code: string;
  name: string;
  latestPeriod: string | null;
  latestTonnes: number | null;
  changeVsPreviousEstimatePct: number | null;
}

interface NdviPoint {
  id: string;
  name: string;
  compositeDate: string | null;
  previousYearDate: string | null;
  current: number | null;
  previousYear: number | null;
  anomaly: number | null;
}

interface AgroSnapshot {
  generatedAt: string;
  sources: { lspa: { url: string }; ndvi: { url: string } };
  lspa: LspaProduct[];
  ndvi: NdviPoint[];
}

const fmtMonth = (period: string | null, locale: string) => {
  if (!period) return "—";
  const [y, m] = period.split("-").map(Number);
  return new Date(y, m - 1, 1).toLocaleDateString(locale === "pt" ? "pt-BR" : "en-US", {
    month: "short",
    year: "numeric",
  });
};

export default function AgroSection() {
  const [, forceUpdate] = useState(0);
  const [data, setData] = useState<AgroSnapshot | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const unsub = subscribe(() => forceUpdate((v) => v + 1));
    return () => { unsub(); };
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const base = import.meta.env.BASE_URL || "/";
        const res = await fetch(`${base}data/agro.json`, { signal: AbortSignal.timeout(8000) });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const json: AgroSnapshot = await res.json();
        if (!json?.lspa?.length) throw new Error("snapshot vazio");
        setData(json);
      } catch {
        setFailed(true);
      }
    })();
  }, []);

  const locale = getLocale();
  const pt = locale === "pt";
  const nf = (n: number, d = 1) =>
    n.toLocaleString(pt ? "pt-BR" : "en-US", { minimumFractionDigits: d, maximumFractionDigits: d });

  const products = (data?.lspa ?? []).filter((p) => p.latestTonnes !== null);
  const points = data?.ndvi ?? [];
  const maxAbs = Math.max(0.05, ...points.map((p) => Math.abs(p.anomaly ?? 0)));

  return (
    <section id="agro" className="border-b border-[#1a1a1a] bg-[#050505]" data-agro-section>
      <div className="max-w-[1440px] mx-auto px-4 py-8">
        <div className="mb-6">
          <div className="flex items-center gap-2 mb-1">
            <Wheat size={12} className="text-[#00FFFF]" />
            <span className="text-[9px] font-mono uppercase tracking-[0.2em] text-[#00FFFF]">
              {pt ? "Agro" : "Agribusiness"}
            </span>
          </div>
          <h2 className="text-lg md:text-xl font-bold text-[#e0e0e0] tracking-tight">
            {pt ? "Safra e vigor da vegetação no cinturão de grãos" : "Harvest and vegetation vigor in Brazil's grain belt"}
          </h2>
          <p className="text-[11px] text-[#888] mt-1 max-w-3xl leading-relaxed">
            {pt
              ? "O agro pesa na balança comercial e no câmbio. Aqui, a estimativa oficial da safra (IBGE) e o vigor da vegetação medido por satélite (NASA), atualizados toda semana."
              : "Agribusiness weighs on Brazil's trade balance and currency. Here: the official harvest estimate (IBGE) and satellite-measured vegetation vigor (NASA), updated weekly."}
          </p>
        </div>

        {failed || !data ? (
          <div className="border border-[#1a1a1a] p-4 text-[11px] font-mono text-[#666]">
            {failed
              ? pt ? "Primeira coleta semanal ainda não publicada. Os dados aparecem aqui após a próxima execução." : "First weekly collection not yet published."
              : pt ? "Carregando…" : "Loading…"}
          </div>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="border border-[#1a1a1a] p-4">
              <div className="flex items-center gap-2 mb-3">
                <Wheat size={11} className="text-[#00FFFF]" />
                <h3 className="text-[10px] font-mono uppercase tracking-widest text-[#bbb]">
                  {pt ? "Estimativa da safra (LSPA/IBGE)" : "Harvest estimate (LSPA/IBGE)"}
                </h3>
              </div>
              <table className="w-full text-[11px]">
                <thead>
                  <tr className="text-[9px] font-mono uppercase text-[#555] border-b border-[#1a1a1a]">
                    <th className="text-left py-1">{pt ? "Produto" : "Crop"}</th>
                    <th className="text-right py-1">{pt ? "Produção (mi t)" : "Output (m t)"}</th>
                    <th className="text-right py-1">{pt ? "Revisão no mês" : "Monthly revision"}</th>
                  </tr>
                </thead>
                <tbody>
                  {products.map((p) => {
                    const c = p.changeVsPreviousEstimatePct;
                    return (
                      <tr key={p.code} className="border-b border-[#111]">
                        <td className="py-1 text-[#ccc]">{p.name}</td>
                        <td className="py-1 text-right font-mono text-[#e0e0e0]">{nf((p.latestTonnes ?? 0) / 1e6)}</td>
                        <td className={`py-1 text-right font-mono ${c === null ? "text-[#555]" : c > 0 ? "text-[#4ade80]" : c < 0 ? "text-[#f87171]" : "text-[#888]"}`}>
                          {c === null ? "—" : `${c > 0 ? "+" : ""}${nf(c, 2)}%`}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              <p className="text-[9px] font-mono text-[#555] mt-2">
                {pt ? "Estimativa de" : "Estimate as of"} {fmtMonth(products[0]?.latestPeriod ?? null, locale)} ·{" "}
                <a href={data.sources.lspa.url} target="_blank" rel="noopener noreferrer" className="text-[#00FFFF]/60 hover:text-[#00FFFF] inline-flex items-center gap-1">
                  IBGE SIDRA 6588 <ExternalLink size={8} />
                </a>
              </p>
            </div>

            <div className="border border-[#1a1a1a] p-4">
              <div className="flex items-center gap-2 mb-3">
                <Satellite size={11} className="text-[#00FFFF]" />
                <h3 className="text-[10px] font-mono uppercase tracking-widest text-[#bbb]">
                  {pt ? "Vigor da vegetação: NDVI contra o ano anterior" : "Vegetation vigor: NDVI vs. a year earlier"}
                </h3>
              </div>
              <ul className="space-y-2">
                {points.map((p) => {
                  const a = p.anomaly;
                  const w = a === null ? 0 : (Math.abs(a) / maxAbs) * 50;
                  return (
                    <li key={p.id} className="text-[11px]">
                      <div className="flex justify-between">
                        <span className="text-[#ccc]">{p.name}</span>
                        <span className="font-mono text-[#888]">
                          {p.current === null ? "—" : nf(p.current, 2)}
                          {p.previousYear !== null && <span className="text-[#555]"> ({pt ? "ano ant." : "prior yr"} {nf(p.previousYear, 2)})</span>}
                        </span>
                      </div>
                      <div className="relative h-1.5 bg-[#111] mt-1" title={a === null ? "" : `${a > 0 ? "+" : ""}${nf(a, 3)}`}>
                        <div className="absolute top-0 bottom-0 left-1/2 w-px bg-[#333]" />
                        {a !== null && (
                          <div
                            className={`absolute top-0 bottom-0 ${a >= 0 ? "bg-[#4ade80]/70" : "bg-[#f87171]/70"}`}
                            style={a >= 0 ? { left: "50%", width: `${w}%` } : { right: "50%", width: `${w}%` }}
                          />
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
              <p className="text-[9px] font-mono text-[#555] mt-3 leading-relaxed">
                {pt
                  ? `Composição de 16 dias de ${points[0]?.compositeDate ?? "—"}. Verde: vegetação mais vigorosa que na mesma janela do ano anterior; vermelho: menos. Mediana dos pixels num quadrado de ~2 km em torno de cada município. `
                  : `16-day composite of ${points[0]?.compositeDate ?? "—"}. Green: more vigorous than the same window a year earlier; red: less. Median of pixels in a ~2 km square around each town. `}
                <a href={data.sources.ndvi.url} target="_blank" rel="noopener noreferrer" className="text-[#00FFFF]/60 hover:text-[#00FFFF] inline-flex items-center gap-1">
                  NASA MODIS · ORNL DAAC <ExternalLink size={8} />
                </a>
              </p>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
