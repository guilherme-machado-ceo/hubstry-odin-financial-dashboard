// Carbono tokenizado: regra única para a coleta (scripts/fetch-data.mjs) e para a tela.
// Os protocolos são escolhidos pelo "id" da DefiLlama, nunca por trecho do nome (issue #94).
// Conferidos em 26/12/2026: api.llama.fi/protocol/toucan-protocol e api.llama.fi/protocol/klimadao.

export const CARBON_PROTOCOLS = [
  { id: "1953", slug: "toucan-protocol", name: "Toucan Protocol" },
  { id: "781", slug: "klimadao", name: "KlimaDAO" },
] as const;

/** reported = a fonte publicou um valor, inclusive zero | no_value = listado sem valor | not_listed = ausente da lista */
export type CarbonStatus = "reported" | "no_value" | "not_listed";

export interface TokenizedCarbonProtocol {
  id?: string; // ausente nos snapshots anteriores a 26/12/2026
  slug?: string;
  name: string;
  tvlUsd: number | null;
  category: string | null;
  status?: CarbonStatus;
}

type LlamaProtocol = { id?: unknown; slug?: unknown; name?: unknown; category?: unknown; tvl?: unknown };

function readTvl(raw: unknown, name: string): number | null {
  if (raw === null || raw === undefined) return null;
  const value = Number.isFinite(raw) ? (raw as number) : -1; // texto, NaN e infinito são recusados
  if (value < 0) throw new Error(`TVL inválido em ${name}`);
  return value;
}

/** Monta as linhas a partir da resposta da API. Zero é valor; ausência nunca vira zero. */
export function selectTokenizedCarbon(protocols: LlamaProtocol[]): TokenizedCarbonProtocol[] {
  return CARBON_PROTOCOLS.map(({ id, slug, name }) => {
    const matches = protocols.filter((p) => String(p.id) === id);
    if (matches.length > 1) throw new Error(`id ${id} duplicado na resposta`);
    const found = matches[0];
    if (!found) return { id, slug, name, tvlUsd: null, category: null, status: "not_listed" };
    if (found.slug !== slug) throw new Error(`id ${id} não corresponde mais a ${slug}`);
    const tvlUsd = readTvl(found.tvl, name);
    const category = typeof found.category === "string" ? found.category : null;
    return { id, slug, name, tvlUsd, category, status: tvlUsd === null ? "no_value" : "reported" };
  });
}

/** Descarta de snapshots antigos o que não é carbono, na tela e na exportação. */
export function onlyCarbonProtocols(rows: TokenizedCarbonProtocol[]): TokenizedCarbonProtocol[] {
  return rows.filter((r) => CARBON_PROTOCOLS.some((p) => (r.id === undefined ? r.name === p.name : r.id === p.id)));
}
