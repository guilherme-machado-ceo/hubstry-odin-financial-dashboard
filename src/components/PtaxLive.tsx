import { useDailyQuotes } from "@/lib/useDailyQuotes";
import { quoteLabel, quoteStatus } from "@/lib/quotes";
import { getLocale } from "@/i18n";

export default function PtaxLive() {
  const snapshot = useDailyQuotes();
  const quote = snapshot.data.ptax;
  const status = quoteStatus("ptax", quote, snapshot.origins.ptax, snapshot.freshness);
  return (
    <div className="flex flex-col">
      <span className="text-[9px] font-mono uppercase text-[#999]">BRL/USD PTAX — {getLocale() === "pt" ? "Compra" : "Buy"} · {quoteLabel(status, getLocale())}</span>
      <span className="text-lg font-mono font-bold text-[#e0e0e0]">{quote.value.toFixed(4)}</span>
      <span className="text-[8px] font-mono text-[#999]">{quote.source ?? "BCB SGS 10813"} · {quote.date}</span>
    </div>
  );
}
