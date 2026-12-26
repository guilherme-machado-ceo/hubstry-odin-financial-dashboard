import { formatUpdatedAt } from "@/lib/api";
import type { DataOrigin } from "@/lib/dataOrigin";
import { getLocale } from "@/i18n";
function label(status: DataOrigin | undefined, pt: boolean): string {
  if (status?.origin !== "snapshot") return pt ? "RESERVA" : "FALLBACK";
  if (status.freshness === "stale") return pt ? "SNAPSHOT DEFASADO" : "STALE SNAPSHOT";
  return "SNAPSHOT";
}
/** Data da coleta ou, nos valores de reserva, a data de referência deles. */
function dateSuffix(status: DataOrigin | undefined, locale: string): string {
  if (status?.updatedAt) return " — " + formatUpdatedAt(status.updatedAt, locale);
  if (!status?.referenceDate) return "";
  const [y, m, d] = status.referenceDate.split("-");
  return " — " + (locale === "pt" ? `${d}/${m}/${y}` : `${m}/${d}/${y}`);
}
function SourceBadge({ name, status }: { name: string; status?: DataOrigin }) {
  const locale = getLocale();
  return <span className="text-[9px] font-mono text-[#888] border border-[#444] px-1.5 py-0.5">{name}: {label(status, locale === "pt")}{dateSuffix(status, locale)}</span>;
}
export default function BlockchainProvenance({ origins }: { origins: Record<string, DataOrigin> }) {
  return <> {["crypto", "stablecoins", "RWA"].map(name => <SourceBadge key={name} name={name} status={origins[name]} />)} </>;
}
