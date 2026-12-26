// ============================================================
// ODIN — Agro: safra (IBGE/LSPA) e vigor da vegetação (NASA MODIS NDVI)
// Lê public/data/agro.json, gravado 1x/semana pelo workflow agro.yml.
// As fontes são independentes: cada painel mostra a data da própria consulta.
// Dados abertos, sem chave e sem IA: cada número vem da fonte oficial.
// ============================================================
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Wheat, Satellite, ExternalLink } from "lucide-react";
import { getLocale, subscribe } from "@/i18n";
import { parseAgro, type AgroView, type HarvestView, type NdviPoint, type VegetationView } from "@/lib/agro";
import ExportButton from "./ExportButton";

const fmtMonth = (period: string | null, locale: string) => {
  if (!period) return "—";
  const [y, m] = period.split("-").map(Number);
  return new Date(y, m - 1, 1).toLocaleDateString(locale === "pt" ? "pt-BR" : "en-US", {
    month: "short",
    year: "numeric",
  });
};

const fmtNumber = (n: number, pt: boolean, d = 1) =>
  n.toLocaleString(pt ? "pt-BR" : "en-US", { minimumFractionDigits: d, maximumFractionDigits: d });

/** Só a data, em UTC, para que o dia não mude com o fuso do visitante. */
const fmtDay = (iso: string | null, pt: boolean) =>
  iso ? new Date(iso).toLocaleDateString(pt ? "pt-BR" : "en-US", { timeZone: "UTC", year: "numeric", month: pt ? "2-digit" : "short", day: "2-digit" }) : "—";

const LINK = "text-[#00FFFF]/60 hover:text-[#00FFFF] inline-flex items-center gap-1";

function Notice({ children }: { children: ReactNode }) {
  return <p role="status" className="border border-[#FF8C00]/40 p-2 mb-3 text-[10px] font-mono text-[#FF8C00] leading-relaxed">{children}</p>;
}

function Unavailable({ name, retrievedAt, pt }: { name: string; retrievedAt: string | null; pt: boolean }) {
  if (!retrievedAt) return <Notice>{pt ? `${name} não respondeu, e ainda não há consulta anterior para mostrar.` : `${name} did not respond, and there is no earlier query to show.`}</Notice>;
  const day = fmtDay(retrievedAt, pt);
  return <Notice>{pt ? `${name} não respondeu na última tentativa. Mantidos os dados da consulta de ${day}.` : `${name} did not respond on the last attempt. Showing data retrieved on ${day}.`}</Notice>;
}

function SeriesEnded({ view, pt }: { view: VegetationView; pt: boolean }) {
  if (!view.seriesEndedAt) return null;
  const ended = fmtDay(view.seriesEndedAt, pt);
  return (
    <Notice>
      {pt
        ? `Série encerrada. O satélite ${view.satellite} (NASA) parou de observar em ${ended}. Estes são os últimos valores publicados e não descrevem a vegetação de hoje. `
        : `Series ended. NASA's ${view.satellite} satellite stopped observing on ${ended}. These are the last published values and do not describe today's vegetation. `}
      {view.seriesEndNoticeUrl && (
        <a href={view.seriesEndNoticeUrl} target="_blank" rel="noopener noreferrer" className="underline">{pt ? "Aviso da NASA" : "NASA notice"}</a>
      )}
    </Notice>
  );
}

function HarvestPanel({ view, locale }: { view: HarvestView; locale: string }) {
  const pt = locale === "pt";
  const nf = (n: number, d = 1) => fmtNumber(n, pt, d);
  return (
    <div className="border border-[#1a1a1a] p-4" data-agro-harvest>
      <div className="flex items-center gap-2 mb-3">
        <Wheat size={11} className="text-[#00FFFF]" />
        <h3 className="text-[10px] font-mono uppercase tracking-widest text-[#bbb]">
          {pt ? "Estimativa da safra (LSPA/IBGE)" : "Harvest estimate (LSPA/IBGE)"}
        </h3>
      </div>
      {view.status === "unavailable" && <Unavailable name="IBGE" retrievedAt={view.retrievedAt} pt={pt} />}
      <table className="w-full text-[11px]">
        <thead>
          <tr className="text-[9px] font-mono uppercase text-[#555] border-b border-[#1a1a1a]">
            <th className="text-left py-1">{pt ? "Produto" : "Crop"}</th>
            <th className="text-right py-1">{pt ? "Produção (mi t)" : "Output (m t)"}</th>
            <th className="text-right py-1">{pt ? "Revisão no mês" : "Monthly revision"}</th>
          </tr>
        </thead>
        <tbody>
          {view.products.map((p) => {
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
        {pt ? "Estimativa de" : "Estimate as of"} {fmtMonth(view.products[0]?.latestPeriod ?? null, locale)} · {pt ? "consulta de" : "retrieved on"} {fmtDay(view.retrievedAt, pt)} ·{" "}
        <a href={view.url} target="_blank" rel="noopener noreferrer" className={LINK}>
          IBGE SIDRA 6588 <ExternalLink size={8} />
        </a>
      </p>
    </div>
  );
}

function AnomalyBar({ anomaly: a, maxAbs, pt }: { anomaly: number | null; maxAbs: number; pt: boolean }) {
  const w = a === null ? 0 : (Math.abs(a) / maxAbs) * 50;
  return (
    <div className="relative h-1.5 bg-[#111] mt-1" title={a === null ? "" : `${a > 0 ? "+" : ""}${fmtNumber(a, pt, 3)}`}>
      <div className="absolute top-0 bottom-0 left-1/2 w-px bg-[#333]" />
      {a !== null && (
        <div
          className={`absolute top-0 bottom-0 ${a >= 0 ? "bg-[#4ade80]/70" : "bg-[#f87171]/70"}`}
          style={a >= 0 ? { left: "50%", width: `${w}%` } : { right: "50%", width: `${w}%` }}
        />
      )}
    </div>
  );
}

function PointRow({ point: p, maxAbs, pt }: { point: NdviPoint; maxAbs: number; pt: boolean }) {
  return (
    <li className="text-[11px]">
      <div className="flex justify-between">
        <span className="text-[#ccc]">{p.name}</span>
        <span className="font-mono text-[#888]">
          {p.current === null ? "—" : fmtNumber(p.current, pt, 2)}
          {p.previousYear !== null && <span className="text-[#555]"> ({pt ? "ano ant." : "prior yr"} {fmtNumber(p.previousYear, pt, 2)})</span>}
        </span>
      </div>
      <AnomalyBar anomaly={p.anomaly} maxAbs={maxAbs} pt={pt} />
    </li>
  );
}

function VegetationPanel({ view, pt }: { view: VegetationView; pt: boolean }) {
  const maxAbs = Math.max(0.05, ...view.points.map((p) => Math.abs(p.anomaly ?? 0)));
  const composites = view.compositeDates.map((d) => fmtDay(d, pt)).join(", ") || "—";
  return (
    <div className="border border-[#1a1a1a] p-4" data-agro-vegetation>
      <div className="flex items-center gap-2 mb-3">
        <Satellite size={11} className="text-[#00FFFF]" />
        <h3 className="text-[10px] font-mono uppercase tracking-widest text-[#bbb]">
          {pt ? "Vigor da vegetação: NDVI contra o ano anterior" : "Vegetation vigor: NDVI vs. a year earlier"}
        </h3>
      </div>
      <SeriesEnded view={view} pt={pt} />
      {view.status === "unavailable" && <Unavailable name="NASA/ORNL DAAC" retrievedAt={view.retrievedAt} pt={pt} />}
      <p className="text-[10px] font-mono text-[#bbb] mb-2">
        {pt ? `Composição de ${view.compositeDays} dias iniciada em ${composites}` : `${view.compositeDays}-day composite starting ${composites}`}
      </p>
      <ul className="space-y-2">
        {view.points.map((p) => <PointRow key={p.id} point={p} maxAbs={maxAbs} pt={pt} />)}
      </ul>
      <p className="text-[9px] font-mono text-[#555] mt-3 leading-relaxed">
        {pt
          ? "Verde: vegetação mais vigorosa que na mesma janela do ano anterior; vermelho: menos. Mediana dos pixels num quadrado de ~2 km em torno de cada município. "
          : "Green: more vigorous than the same window a year earlier; red: less. Median of pixels in a ~2 km square around each town. "}
        {pt ? "Satélite" : "Satellite"} {view.satellite} · {view.sensor} · {view.product} · {view.resolutionM} m · {pt ? "consulta de" : "retrieved on"} {fmtDay(view.retrievedAt, pt)} ·{" "}
        <a href={view.url} target="_blank" rel="noopener noreferrer" className={LINK}>
          NASA · ORNL DAAC <ExternalLink size={8} />
        </a>
      </p>
    </div>
  );
}

export function AgroPanels({ view, locale }: { view: AgroView; locale: string }) {
  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <HarvestPanel view={view.harvest} locale={locale} />
      <VegetationPanel view={view.vegetation} pt={locale === "pt"} />
    </div>
  );
}

export default function AgroSection() {
  const [, forceUpdate] = useState(0);
  const [data, setData] = useState<AgroView | null>(null);
  const [failed, setFailed] = useState(false);
  const chartRef = useRef<HTMLDivElement>(null);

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
        setData(parseAgro(await res.json()));
      } catch {
        setFailed(true);
      }
    })();
  }, []);

  const locale = getLocale();
  const pt = locale === "pt";

  return (
    <section id="agro" className="border-b border-[#1a1a1a] bg-[#050505]" data-agro-section>
      <div className="max-w-[1440px] mx-auto px-4 py-8">
        <div className="mb-6 flex items-start justify-between gap-4">
          <div>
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
                ? "O agro pesa na balança comercial e no câmbio. Aqui, a estimativa oficial da safra (IBGE), consultada toda semana, e a última medição do vigor da vegetação por satélite (NASA). Cada painel mostra a sua própria data."
                : "Agribusiness weighs on Brazil's trade balance and currency. Here: the official harvest estimate (IBGE), checked weekly, and the latest satellite measurement of vegetation vigor (NASA). Each panel shows its own date."}
            </p>
          </div>
          {data && <ExportButton chartRef={chartRef} filename="odin-agro" jsonData={{ ...data }} />}
        </div>

        {failed || !data ? (
          <div className="border border-[#1a1a1a] p-4 text-[11px] font-mono text-[#666]">
            {failed
              ? pt ? "Primeira coleta semanal ainda não publicada. Os dados aparecem aqui após a próxima execução." : "First weekly collection not yet published."
              : pt ? "Carregando…" : "Loading…"}
          </div>
        ) : (
          <div ref={chartRef}><AgroPanels view={data} locale={locale} /></div>
        )}
      </div>
    </section>
  );
}
