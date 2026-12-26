import type { SnapshotResult } from "./api.ts";

/** Procedência exibida na tela e gravada na exportação. */
export interface DataOrigin extends Pick<SnapshotResult<unknown>, "origin" | "freshness" | "updatedAt"> {
  referenceDate?: string; // data dos valores de reserva, quando origin = "fallback"
  loading?: boolean; // leitura do snapshot ainda em andamento
}

export function pendingOrigin(referenceDate: string): DataOrigin {
  return { origin: "fallback", freshness: "unknown", updatedAt: null, referenceDate, loading: true };
}

export function settledOrigin(res: SnapshotResult<unknown>, referenceDate: string): DataOrigin {
  const origin: DataOrigin = { origin: res.origin, freshness: res.freshness, updatedAt: res.updatedAt };
  return res.origin === "fallback" ? { ...origin, referenceDate } : origin;
}

/** Conteúdo do JSON exportado; indefinido enquanto alguma leitura não terminou. */
export function exportWhenSettled<T extends object>(data: T, origins: Record<string, DataOrigin>): (T & { provenance: Record<string, DataOrigin> }) | undefined {
  return Object.values(origins).some((o) => o.loading) ? undefined : { ...data, provenance: origins };
}
