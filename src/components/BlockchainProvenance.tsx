import { formatUpdatedAt, type SnapshotResult } from "@/lib/api";
import { getLocale } from "@/i18n";
type Status = Pick<SnapshotResult<unknown>, "origin" | "freshness" | "updatedAt">;
function label(status: Status | undefined, pt: boolean): string {
  if (status?.origin !== "snapshot") return pt ? "RESERVA" : "FALLBACK";
  if (status.freshness === "stale") return pt ? "SNAPSHOT DEFASADO" : "STALE SNAPSHOT";
  return "SNAPSHOT";
}
function SourceBadge({ name, status }: { name: string; status?: Status }) {
  const locale = getLocale();
  return <span className="text-[9px] font-mono text-[#888] border border-[#444] px-1.5 py-0.5">{name}: {label(status, locale === "pt")}{status?.updatedAt ? " — " + formatUpdatedAt(status.updatedAt, locale) : ""}</span>;
}
export default function BlockchainProvenance({ origins }: { origins: Record<string, Status> }) {
  return <> {["crypto", "stablecoins", "RWA"].map(name => <SourceBadge key={name} name={name} status={origins[name]} />)} </>;
}
