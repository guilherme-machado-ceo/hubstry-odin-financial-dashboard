// ============================================================
// ODIN — Chuva por estação no RJ (CL-01, experimental)
// Lê public/data/rainfall-rj.json, gravado pelo workflow rainfall.yml
// (UNIPLU-BR via pyuniplu). Série HISTÓRICA de estações, até 2025:
// não é monitoramento em tempo real nem alerta. Sem IA, sem estimativa:
// cada número vem da agregação determinística documentada no JSON.
// Sem snapshot válido, a seção não é renderizada (bootstrap, CL01-R06).
// ============================================================
import { useEffect, useMemo, useState } from "react";
import {
  ComposedChart, Bar, Line, LineChart, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, ReferenceLine,
} from "recharts";
import { CloudRain, ExternalLink, Info } from "lucide-react";
import { getLocale, subscribe } from "@/i18n";
import { isRainSnapshot, lastCalendarMonths, type RainSnapshot } from "@/data/rainfall";

export default function RainfallSection() {
  const [, forceUpdate] = useState(0);
  const [data, setData] = useState<RainSnapshot | null>(null);
  const [code, setCode] = useState<string>("");

  useEffect(() => {
    const unsub = subscribe(() => forceUpdate((v) => v + 1));
    return () => { unsub(); };
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const base = import.meta.env.BASE_URL || "/";
        const res = await fetch(`${base}data/rainfall-rj.json`, { signal: AbortSignal.timeout(8000) });
        if (!res.ok) return;
        const json: unknown = await res.json();
        if (isRainSnapshot(json)) {
          setData(json);
          setCode(json.stations[0].code);
        }
      } catch {
        // Sem snapshot (antes do bootstrap) ou arquivo inválido: a seção não aparece.
      }
    })();
  }, []);

  const station = data?.stations.find((s) => s.code === code) ?? data?.stations[0];
  const months = useMemo(() => (data && station ? lastCalendarMonths(data, station, 24) : []), [data, station]);

  if (!data || !station) return null;

  const pt = getLocale() === "pt";
  const nf = (n: number, d = 1) =>
    n.toLocaleString(pt ? "pt-BR" : "en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
  const fmtYm = (ym: string) => {
    const [y, m] = ym.split("-").map(Number);
    return new Date(y, m - 1, 1).toLocaleDateString(pt ? "pt-BR" : "en-US", { month: "short", year: "2-digit" });
  };
  const invalid = months.filter((m) => m.p === null).length;
  const sc = data.scope;
  const tooltipStyle = { background: "#0a0a0a", border: "1px solid #222", fontSize: 11, fontFamily: "monospace" };

  return (
    <section id="rainfall" className="border-b border-[#1a1a1a] bg-[#050505]" data-rainfall-section aria-labelledby="rainfall-title">
      <div className="max-w-[1440px] mx-auto px-4 py-8">
        <div className="mb-6">
          <div className="flex items-center gap-2 mb-1">
            <CloudRain size={12} className="text-[#00FFFF]" />
            <span className="text-[9px] font-mono uppercase tracking-[0.2em] text-[#00FFFF]">
              {pt ? "Clima · experimental" : "Climate · experimental"}
            </span>
          </div>
          <h2 id="rainfall-title" className="text-lg md:text-xl font-bold text-[#e0e0e0] tracking-tight">
            {pt ? "Chuva por estação no Rio de Janeiro: série histórica e anomalia" : "Rainfall by gauge in Rio de Janeiro: historical series and anomaly"}
          </h2>
          <p className="text-[11px] text-[#888] mt-1 max-w-3xl leading-relaxed">
            {pt
              ? `Total mensal de chuva de estações pluviométricas do UNIPLU-BR (base unificada de chuva do Brasil) e a diferença para a média do mesmo mês em ${data.method.reference}. Cada estação é lida separadamente: não há média estadual.`
              : `Monthly rainfall totals from UNIPLU-BR rain gauges (Brazil's unified rainfall dataset) and the difference from the same month's ${data.method.reference} average. Each gauge is read separately: there is no state average.`}
          </p>
          <p className="text-[11px] font-mono text-[#f5c542] mt-2 flex items-start gap-1.5" role="note">
            <Info size={11} className="mt-[2px] shrink-0" />
            {pt ? data.disclaimer.pt : data.disclaimer.en}
          </p>
        </div>

        <div className="border border-[#1a1a1a] p-4">
          <div className="flex flex-wrap items-end justify-between gap-3 mb-3">
            <label className="text-[10px] font-mono uppercase tracking-widest text-[#bbb] flex flex-col gap-1">
              {pt ? "Estação" : "Rain gauge"}
              <select
                value={station.code}
                onChange={(e) => setCode(e.target.value)}
                className="bg-[#0a0a0a] border border-[#222] text-[#e0e0e0] text-[11px] normal-case tracking-normal px-2 py-1"
              >
                {data.stations.map((s) => (
                  <option key={s.code} value={s.code}>
                    {s.name} · {s.code}{s.network ? ` · ${s.network}` : ""}
                  </option>
                ))}
              </select>
            </label>
            <span className="text-[10px] font-mono text-[#888]">
              {pt
                ? `${sc.stationsEligible} de ${sc.dailyStationsEvaluated} estações diárias do RJ passaram nos critérios`
                : `${sc.stationsEligible} of ${sc.dailyStationsEvaluated} daily RJ gauges met the criteria`}
            </span>
          </div>

          <h3 className="text-[10px] font-mono uppercase tracking-widest text-[#bbb] mb-2">
            {pt ? "Total mensal (barras) e média de referência (linha tracejada), mm" : "Monthly total (bars) and reference average (dashed line), mm"}
          </h3>
          <div className="h-56" role="img" aria-label={pt ? `Chuva mensal da estação ${station.name}, últimos 24 meses da série` : `Monthly rainfall at ${station.name}, last 24 months of the series`}>
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={months} margin={{ top: 4, right: 8, left: -12, bottom: 0 }}>
                <CartesianGrid stroke="#151515" vertical={false} />
                <XAxis dataKey="ym" tickFormatter={fmtYm} tick={{ fill: "#666", fontSize: 9 }} interval={2} />
                <YAxis tick={{ fill: "#666", fontSize: 9 }} />
                <Tooltip contentStyle={tooltipStyle} labelFormatter={(l) => fmtYm(String(l))}
                  formatter={(v, n) => [v === null || v === undefined ? "—" : `${nf(Number(v))} mm`, n === "p" ? (pt ? "Total do mês" : "Monthly total") : (pt ? "Média de referência" : "Reference average")]} />
                <Bar dataKey="p" fill="#00FFFF" fillOpacity={0.55} isAnimationActive={false} />
                <Line dataKey="normal" stroke="#888" strokeDasharray="4 3" dot={false} isAnimationActive={false} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>

          <h3 className="text-[10px] font-mono uppercase tracking-widest text-[#bbb] mt-5 mb-2">
            {pt ? "Anomalia: total do mês menos a média de referência, mm" : "Anomaly: monthly total minus the reference average, mm"}
          </h3>
          <div className="h-40" role="img" aria-label={pt ? "Anomalia mensal de chuva; lacunas indicam meses sem dado completo" : "Monthly rainfall anomaly; gaps mark months without complete data"}>
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={months} margin={{ top: 4, right: 8, left: -12, bottom: 0 }}>
                <CartesianGrid stroke="#151515" vertical={false} />
                <XAxis dataKey="ym" tickFormatter={fmtYm} tick={{ fill: "#666", fontSize: 9 }} interval={2} />
                <YAxis tick={{ fill: "#666", fontSize: 9 }} />
                <ReferenceLine y={0} stroke="#333" />
                <Tooltip contentStyle={tooltipStyle} labelFormatter={(l) => fmtYm(String(l))}
                  formatter={(v) => [v === null || v === undefined ? (pt ? "sem dado completo" : "no complete data") : `${Number(v) > 0 ? "+" : ""}${nf(Number(v))} mm`, pt ? "Anomalia" : "Anomaly"]} />
                <Line dataKey="anom" stroke="#00FFFF" strokeWidth={1.5} connectNulls={false} dot={{ r: 2 }} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>

          <p className="text-[9px] font-mono text-[#555] mt-3 leading-relaxed">
            {pt
              ? `Últimos 24 meses-calendário da série (até ${fmtYm(sc.seriesEnd)}). ${invalid} mês(es) sem dado completo aparecem como lacuna: pela regra da OMM (WMO-No. 1203), um total mensal só é calculado com todos os dias observados, e nada é estimado. Média de referência: ${data.method.reference}, com pelo menos 24 dos 30 anos válidos. Estação ${station.code}${station.responsible ? ` (${station.responsible})` : ""}.`
              : `Last 24 calendar months of the series (to ${fmtYm(sc.seriesEnd)}). ${invalid} month(s) without complete data appear as gaps: under the WMO rule (WMO-No. 1203), a monthly total is computed only when every day was observed, and nothing is estimated. Reference average: ${data.method.reference}, with at least 24 of 30 valid years. Gauge ${station.code}${station.responsible ? ` (${station.responsible})` : ""}.`}{" "}
            <a href={data.dataset.url} target="_blank" rel="noopener noreferrer" className="text-[#00FFFF]/60 hover:text-[#00FFFF] inline-flex items-center gap-1">
              {data.attribution} <ExternalLink size={8} />
            </a>
          </p>
        </div>
      </div>
    </section>
  );
}
