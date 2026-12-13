// ============================================================
// ODIN API HELPER — padrão snapshot + live fetch com fallback
// Snapshots: JSONs versionados em /public/data (ver scripts/fetch-data.mjs)
// Live: chamadas diretas a APIs sem chave e CORS livre (mempool.space)
// ============================================================

export interface SnapshotResult<T> {
  data: T;
  updatedAt: string | null;
  origin: "snapshot" | "fallback";
  freshness: "fresh" | "stale" | "unknown";
}

export function isJsonResponse(res: Response): boolean {
  const mime = (res.headers.get("content-type") || "").split(";")[0].trim().toLowerCase();
  return mime === "application/json" || /^application\/[\w.+-]+\+json$/.test(mime);
}

export const CLOCK_SKEW_MS = 10 * 60 * 1000;

export function classifySnapshot<T>(json: unknown, fallback: T, validate: (data: unknown) => boolean, maxAgeMs?: number, now = Date.now()): SnapshotResult<T> {
  const invalid: SnapshotResult<T> = { data: fallback, updatedAt: null, origin: "fallback", freshness: "unknown" };
  if (!json || typeof json !== "object" || Array.isArray(json)) return invalid;
  const envelope = json as Record<string, unknown>;
  if (typeof envelope.updatedAt !== "string" || !/^\d{4}-\d{2}-\d{2}T/.test(envelope.updatedAt)) return invalid;
  const timestamp = Date.parse(envelope.updatedAt);
  if (!Number.isFinite(timestamp) || timestamp > now + CLOCK_SKEW_MS || envelope.data == null || !validate(envelope.data)) return invalid;
  return { data: envelope.data as T, updatedAt: envelope.updatedAt, origin: "snapshot", freshness: maxAgeMs === undefined || timestamp > now ? "unknown" : now - timestamp > maxAgeMs ? "stale" : "fresh" };
}

/** Lê snapshot com validação de MIME, envelope e estrutura do consumidor. */
export async function fetchSnapshot<T>(file: string, fallback: T, validate: (data: unknown) => boolean, maxAgeMs?: number, timeoutMs = 6000): Promise<SnapshotResult<T>> {
  try {
    const base = import.meta.env?.BASE_URL || "/";
    const res = await fetch(`${base}data/${file}`, { signal: AbortSignal.timeout(timeoutMs) });
    if (!res.ok || !isJsonResponse(res)) throw new Error("Invalid snapshot response");
    return classifySnapshot(await res.json(), fallback, validate, maxAgeMs);
  } catch {
    return { data: fallback, updatedAt: null, origin: "fallback", freshness: "unknown" };
  }
}

/** Fetch JSON genérico com timeout (APIs live sem chave). Lança erro em falha. */
export async function fetchJson<T>(url: string, timeoutMs = 6000): Promise<T> {
  const res = await fetch(url, { signal: AbortSignal.timeout(timeoutMs) });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return (await res.json()) as T;
}

/** Formata ISO do snapshot para exibição curta no badge, com fuso explícito
 *  (armazenamento sempre em UTC ISO 8601; renderização no fuso do visitante). */
export function formatUpdatedAt(iso: string | null, locale: string): string {
  if (!iso) return "";
  try {
    return new Date(iso).toLocaleString(locale === "pt" ? "pt-BR" : "en-US", {
      day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", timeZoneName: "short",
    });
  } catch {
    return iso;
  }
}
