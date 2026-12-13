import { useRef } from "react";
import { useDailyQuotes } from "@/lib/useDailyQuotes";
import { quoteLabel, quoteStatus, validQuote } from "@/lib/quotes";
import { Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend, LineChart } from "recharts";
import { openMarkets, formatDay } from "@/data/openMarkets";
import { term } from "@/data/glossary";
import { t, getLocale } from "@/i18n";
import ExportButton from "./ExportButton";
import { Share2 } from "lucide-react";

interface Props { onSourceClick: (id: string) => void; onEmbedClick: (id: string) => void; }

// Médias anuais de Brent e WTI (EIA via FRED), calculadas por
// scripts/fetch-open-markets.mjs. A produção do bloco e o volume em yuan saíram (PR 2c):
// sem série aberta compatível.
const oil = openMarkets.oil;
const oilData = Object.keys(oil.brent?.annual ?? {}).map((y) => ({ year: Number(y), brent: oil.brent?.annual[y], wti: oil.wti?.annual[y] }));

export default function OilVectorChart({ onSourceClick, onEmbedClick }: Props) {
  const chartRef = useRef<HTMLDivElement>(null);
  const snapshot = useDailyQuotes();
  const locale = getLocale();
  const money = (v: number) => v.toLocaleString(locale === "pt" ? "pt-BR" : "en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });


  return (
    <section id="oil" className="border-b border-[#1a1a1a] bg-[#050505]">
      <div className="max-w-[1440px] mx-auto px-4 py-8" ref={chartRef}>
        <div className="flex items-start justify-between mb-6">
          <div>

            <h2 className="text-xl font-bold text-[#e0e0e0] tracking-tight">{t("oil.title")}</h2>
            <p className="text-[11px] font-mono text-[#555] mt-1 max-w-2xl leading-relaxed">{t("oil.subtitle")}</p>
          </div>
          <div className="flex items-center gap-2">
            <ExportButton chartRef={chartRef} filename="oil-vector" jsonData={{ method: locale === "pt" ? oil.methodPt : oil.methodEn, oil: oilData, latest: { brent: oil.brent?.latest, wti: oil.wti?.latest }, quotes: snapshot }} />
            <button onClick={() => onEmbedClick("oil")} className="flex items-center gap-1.5 px-2.5 py-1 text-[11px] font-mono text-[#555] hover:text-[#00FFFF] transition-colors border border-[#222] hover:border-[#00FFFF]/40"><Share2 size={12} /></button>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-px bg-[#1a1a1a] border border-[#222] mb-6">
          {(["brent", "wti"] as const).map(key => {
            const quote = snapshot.data[key];
            const status = quoteStatus(key, quote, snapshot.origins[key], snapshot.freshness);
            return <div key={key} className="bg-[#0a0a0a] p-4 font-mono">
              <div className="text-[10px] text-[#999] uppercase">{key} · {quoteLabel(status, locale)}</div>
              <div className="text-xl text-[#e0e0e0]">{validQuote(quote) ? `US$ ${money(quote.value)}` : "—"}</div>
              <div className="text-[9px] text-[#999]">EIA / FRED · {quote.date || "—"}</div>
            </div>;
          })}
        </div>

        <div className="h-[400px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={oilData} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1a1a1a" />
              <XAxis dataKey="year" tick={{ fontSize: 10, fill: "#555", fontFamily: "JetBrains Mono" }} axisLine={{ stroke: "#222" }} tickLine={false} />
              <YAxis tick={{ fontSize: 10, fill: "#555", fontFamily: "JetBrains Mono" }} axisLine={false} tickLine={false} label={{ value: locale === "pt" ? "US$/barril" : "US$/bbl", angle: -90, position: "insideLeft", offset: 10, style: { fontSize: 9, fill: "#555" } }} />
              <Tooltip contentStyle={{ backgroundColor: "#111", border: "1px solid #222", borderRadius: 0, fontSize: 11, fontFamily: "JetBrains Mono", color: "#e0e0e0" }} />
              <Legend wrapperStyle={{ fontSize: 10, fontFamily: "JetBrains Mono", color: "#555" }} />
              <Line type="monotone" dataKey="brent" name={t("oil.seriesBrent")} stroke="#FF8C00" strokeWidth={2} dot={false} />
              <Line type="monotone" dataKey="wti" name={t("oil.seriesWTI")} stroke="#e0e0e0" strokeWidth={1} strokeDasharray="4 4" dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>

        {oil.brent && (
          <p className="mt-2 text-[9px] font-mono text-[#666]" data-oil-latest>
            {locale === "pt" ? "Referência da série histórica" : "Historical series reference"}: Brent US$ {money(oil.brent.latest.value)} ({formatDay(oil.brent.latest.date, locale)}){oil.wti ? ` · WTI US$ ${money(oil.wti.latest.value)} (${formatDay(oil.wti.latest.date, locale)})` : ""} · <span data-term="derived">{term("derived", locale)}</span> {locale === "pt" ? "(médias anuais)" : "(annual averages)"} · <span data-term="verified">{term("verified", locale)}</span>
          </p>
        )}
        <div className="mt-4 flex items-center justify-between">
          <button onClick={() => onSourceClick("eia-fred")} className="text-[9px] font-mono text-[#444] hover:text-[#00FFFF] transition-colors">
            {t("oil.source")} →
          </button>
        </div>
      </div>
    </section>
  );
}
