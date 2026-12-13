import { useEffect, useState, useRef } from "react";
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell } from "recharts";
import { t, getLocale } from "@/i18n";
import ExportButton from "./ExportButton";
import { loadClimate, CLIMATE_STATIONS, FALLBACK_CLIMATE, type ClimateData } from "@/lib/loadClimate";
import ClimateProvenance from "./ClimateProvenance";
import { Share2, CloudRain, Thermometer, Wind } from "lucide-react";

interface Props { onSourceClick: (id: string) => void; onEmbedClick: (id: string) => void; }

export default function ClimateVectorChart({ onSourceClick, onEmbedClick }: Props) {
  const chartRef = useRef<HTMLDivElement>(null);
  const [data, setData] = useState<ClimateData[]>(FALLBACK_CLIMATE);
  const [observed, setObserved] = useState<string[]>([]);
  const [lastUpdated, setLastUpdated] = useState<string>("");
  const locale = getLocale();

  useEffect(() => {
    loadClimate(locale).then(result => {
      if (!result) return;
      setData(result.results);
      setObserved(result.successful);
      setLastUpdated(result.lastUpdated);
    });
  }, [locale]);

  const jsonData = { climate: data, provenance: data.map(c => ({ city: c.city, origin: observed.includes(c.city) ? "archive-api" : "fallback" })) };
  const riskColors: Record<string, string> = { drought: "#FF8C00", flood: "#4488FF", heat: "#FF4444", storm: "#FF00FF", normal: "#00FF88" };
  const riskLabelsPt: Record<string, string> = { drought: "Seca", flood: "Inundação", heat: "Onda de calor", storm: "Tempestade", normal: "Normal" };
  const riskLabelsEn: Record<string, string> = { drought: "Drought", flood: "Flood risk", heat: "Heat wave", storm: "Storm", normal: "Normal" };

  return (
    <section id="climate" className="border-b border-[#1a1a1a] bg-[#050505]">
      <div className="max-w-[1440px] mx-auto px-4 py-8" ref={chartRef}>
        <div className="flex items-start justify-between mb-6">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <ClimateProvenance count={observed.length} total={CLIMATE_STATIONS.length} lastUpdated={lastUpdated} />
            </div>
            <h2 className="text-xl font-bold text-[#e0e0e0] tracking-tight">{t("climate.title")}</h2>
            <p className="text-[11px] font-mono text-[#555] mt-1 max-w-2xl leading-relaxed">{t("climate.subtitle")}</p>
          </div>
          <div className="flex items-center gap-2">
            <ExportButton chartRef={chartRef} filename="climate-vector" jsonData={jsonData} />
            <button onClick={() => onEmbedClick("climate")} className="flex items-center gap-1.5 px-2.5 py-1 text-[11px] font-mono text-[#555] hover:text-[#00FFFF] transition-colors border border-[#222] hover:border-[#00FFFF]/40"><Share2 size={12} /></button>
          </div>
        </div>

        <div className="grid grid-cols-3 gap-px bg-[#1a1a1a] border border-[#1a1a1a] mb-6">
          <div className="bg-[#0a0a0a] p-3 flex items-center gap-3">
            <Thermometer size={14} className="text-[#FF4444]" />
            <div>
              <div className="text-[9px] font-mono text-[#555] uppercase tracking-widest">{t("climate.avgTempAnomaly")}</div>
              <div className="text-lg font-mono font-bold text-[#FF4444]">+{(data.reduce((a, c) => a + c.tempAnomaly, 0) / data.length).toFixed(1)}°C</div>
            </div>
          </div>
          <div className="bg-[#0a0a0a] p-3 flex items-center gap-3">
            <CloudRain size={14} className="text-[#4488FF]" />
            <div>
              <div className="text-[9px] font-mono text-[#555] uppercase tracking-widest">{t("climate.avgPrecipAnomaly")}</div>
              <div className="text-lg font-mono font-bold text-[#4488FF]">{Math.round(data.reduce((a, c) => a + c.precipAnomaly, 0) / data.length)}%</div>
            </div>
          </div>
          <div className="bg-[#0a0a0a] p-3 flex items-center gap-3">
            <Wind size={14} className="text-[#FF8C00]" />
            <div>
              <div className="text-[9px] font-mono text-[#555] uppercase tracking-widest">{t("climate.highRiskCities")}</div>
              <div className="text-lg font-mono font-bold text-[#FF8C00]">{data.filter((c) => c.riskScore > 50).length}/8</div>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div>
            <div className="text-[9px] font-mono uppercase tracking-widest text-[#555] mb-3">{t("climate.riskScoreTitle")}</div>
            <div className="h-[300px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data} layout="vertical" margin={{ top: 5, right: 10, left: 40, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1a1a1a" horizontal={false} />
                  <XAxis type="number" tick={{ fontSize: 9, fill: "#555", fontFamily: "JetBrains Mono" }} axisLine={{ stroke: "#222" }} tickLine={false} domain={[0, 100]} />
                  <YAxis type="category" dataKey={locale === "pt" ? "cityPt" : "city"} tick={{ fontSize: 9, fill: "#888", fontFamily: "JetBrains Mono" }} axisLine={{ stroke: "#222" }} tickLine={false} width={55} />
                  <Tooltip contentStyle={{ backgroundColor: "#111", border: "1px solid #222", borderRadius: 0, fontSize: 10, fontFamily: "JetBrains Mono", color: "#e0e0e0" }} formatter={(v: number) => [`${v}/100`, t("climate.risk")]} />
                  <Bar dataKey="riskScore" barSize={12} radius={[0, 2, 2, 0]}>
                    {data.map((entry, i) => <Cell key={i} fill={riskColors[entry.type] || "#888"} fillOpacity={0.8} />)}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
          <div>
            <div className="text-[9px] font-mono uppercase tracking-widest text-[#555] mb-3">{t("climate.tempAnomalyTitle")}</div>
            <div className="h-[300px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data} layout="vertical" margin={{ top: 5, right: 10, left: 40, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1a1a1a" horizontal={false} />
                  <XAxis type="number" tick={{ fontSize: 9, fill: "#555", fontFamily: "JetBrains Mono" }} axisLine={{ stroke: "#222" }} tickLine={false} />
                  <YAxis type="category" dataKey={locale === "pt" ? "cityPt" : "city"} tick={{ fontSize: 9, fill: "#888", fontFamily: "JetBrains Mono" }} axisLine={{ stroke: "#222" }} tickLine={false} width={55} />
                  <Tooltip contentStyle={{ backgroundColor: "#111", border: "1px solid #222", borderRadius: 0, fontSize: 10, fontFamily: "JetBrains Mono", color: "#e0e0e0" }} formatter={(v: number) => [`+${v}°C`, t("climate.tempAnomaly")]} />
                  <Bar dataKey="tempAnomaly" barSize={12} radius={[0, 2, 2, 0]} fill="#FF4444" fillOpacity={0.8} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-4">
          {Object.entries(riskColors).map(([type, color]) => (
            <div key={type} className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: color }} />
              <span className="text-[9px] font-mono text-[#666]">{locale === "pt" ? riskLabelsPt[type] : riskLabelsEn[type]}</span>
            </div>
          ))}
        </div>

        <div className="mt-4">
          <button onClick={() => onSourceClick("open-meteo")} className="text-[9px] font-mono text-[#444] hover:text-[#00FFFF] transition-colors">
            {t("climate.source")}: Open-Meteo (API sem chave) →
          </button>
        </div>
        <div className="mt-1 text-[8px] font-mono text-[#444]">{t("climate.scoreNote")}</div>
      </div>
    </section>
  );
}

