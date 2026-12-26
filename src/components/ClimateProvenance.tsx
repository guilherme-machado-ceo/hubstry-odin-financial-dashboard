import { getLocale } from "@/i18n";
const labels = {
  pt: { fallback: "RESERVA", complete: "ARQUIVO HISTÓRICO", partial: "HISTÓRICO PARCIAL" },
  en: { fallback: "FALLBACK", complete: "HISTORICAL ARCHIVE", partial: "PARTIAL ARCHIVE" },
};
import { climateIntegrity } from "@/lib/climateProvenance";
export default function ClimateProvenance({ count, total, lastUpdated }: { count: number; total: number; lastUpdated: string }) {
  const pt = getLocale() === "pt";
  const status = climateIntegrity(Array.from({length: count}, (_, i) => String(i)), total);
  const timestamp = count > 0 && lastUpdated ? " · " + (pt ? "consulta: " : "fetched: ") + lastUpdated : "";
  return <span className="text-[9px] font-mono text-[#888] border border-[#444] px-1.5 py-0.5">{labels[pt ? "pt" : "en"][status]} — {count}/{total}{timestamp}</span>;
}
