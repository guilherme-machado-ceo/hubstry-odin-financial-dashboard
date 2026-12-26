import { t, getLocale } from "@/i18n";
import { formatUpdatedAt, type SnapshotResult } from "@/lib/api";
import type { TokenizedCarbonProtocol } from "@/lib/tokenizedCarbon";

type Origin = Pick<SnapshotResult<unknown>, "origin" | "freshness" | "updatedAt">;
interface Props { rows: TokenizedCarbonProtocol[]; origin?: Origin; format: (v: number) => string; }

function Note({ text }: { text: string }) {
  return <p role="status" className="text-[10px] font-mono text-[#FF8C00] mb-2">{text}</p>;
}

function Value({ row, format }: { row: TokenizedCarbonProtocol; format: (v: number) => string }) {
  if (row.tvlUsd !== null) return <div className="text-sm font-mono font-bold text-[#00FF88]">{format(row.tvlUsd)}</div>;
  return <div className="text-[10px] font-mono text-[#999]">{t(row.status === "not_listed" ? "blockchain.tokenNotListed" : "blockchain.tokenNoValue")}</div>;
}

/** Valor, zero, ausência de valor, coleta atrasada e falha de leitura são estados diferentes. */
export default function TokenizedCarbon({ rows, origin, format }: Props) {
  if (!origin) return null; // leitura em andamento
  if (origin.origin === "fallback") return <Note text={t("blockchain.tokenLoadFailed")} />;
  return (
    <>
      {origin.freshness === "stale" && <Note text={`${t("blockchain.tokenStale")} ${formatUpdatedAt(origin.updatedAt, getLocale())}`} />}
      <div className="flex flex-wrap gap-4 mb-2">
        {rows.map((row) => (
          <div key={row.name}>
            <div className="text-[9px] font-mono text-[#999]">{row.name}</div>
            <Value row={row} format={format} />
          </div>
        ))}
      </div>
    </>
  );
}
