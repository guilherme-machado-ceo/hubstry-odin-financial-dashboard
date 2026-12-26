// Agro: lê public/data/agro.json e separa as duas fontes (IBGE e NASA), cada uma com a sua data.
// Aceita os arquivos históricos, que não traziam situação, data por fonte nem a identificação do satélite.

export interface LspaProduct {
  code: string;
  name: string;
  latestPeriod: string | null;
  latestTonnes: number | null;
  changeVsPreviousEstimatePct: number | null;
}

export interface NdviPoint {
  id: string;
  name: string;
  compositeDate: string | null;
  previousYearDate: string | null;
  current: number | null;
  previousYear: number | null;
  anomaly: number | null;
}

/** unavailable = a última tentativa falhou; os dados, se houver, são da consulta anterior */
export type SourceStatus = "ok" | "unavailable";

interface SourceView { url: string; status: SourceStatus; retrievedAt: string | null }
export interface SatelliteId { satellite: string; sensor: string; product: string; resolutionM: number; compositeDays: number; seriesEndedAt: string | null; seriesEndNoticeUrl: string | null }
export interface HarvestView extends SourceView { products: LspaProduct[] }
export interface VegetationView extends SourceView, SatelliteId { points: NdviPoint[]; compositeDates: string[] }
export interface AgroView { harvest: HarvestView; vegetation: VegetationView }

/** Única série de NDVI publicada até hoje. O Terra parou de observar em 1/12/2026. */
export const TERRA_MODIS: SatelliteId = {
  satellite: "Terra",
  sensor: "MODIS",
  product: "MOD13Q1 v061",
  resolutionM: 250,
  compositeDays: 16,
  seriesEndedAt: "2026-12-01",
  seriesEndNoticeUrl: "https://earthdata.nasa.gov/data/alerts-outages/new-terra-observations-cease-december-1-2026",
};

type RawSource = { url: string; status?: SourceStatus } & Partial<SatelliteId>;
interface AgroSnapshot {
  generatedAt: string;
  retrievedAt?: Record<"lspa" | "ndvi", string | null>;
  sources: { lspa: RawSource; ndvi: RawSource };
  lspa: LspaProduct[];
  ndvi: NdviPoint[];
}

/** Nunca usa generatedAt quando há data por fonte: safra nova não rejuvenesce a vegetação. */
function sourceView(raw: AgroSnapshot, key: "lspa" | "ndvi"): SourceView {
  const { url, status = "ok" } = raw.sources[key];
  return { url, status, retrievedAt: raw.retrievedAt ? raw.retrievedAt[key] : raw.generatedAt };
}

function satelliteId(source: RawSource): SatelliteId {
  if (!source.product) return TERRA_MODIS; // arquivos até 23/12/2026
  const { satellite = "", sensor = "", product, resolutionM = 0, compositeDays = 0, seriesEndedAt = null, seriesEndNoticeUrl = null } = source;
  return { satellite, sensor, product, resolutionM, compositeDays, seriesEndedAt, seriesEndNoticeUrl };
}

export function parseAgro(json: unknown): AgroView {
  const raw = json as AgroSnapshot;
  if (!raw?.lspa || !raw.ndvi || raw.lspa.length + raw.ndvi.length === 0) throw new Error("snapshot vazio");
  const compositeDates = [...new Set(raw.ndvi.flatMap((p) => p.compositeDate ?? []))].sort();
  return {
    harvest: { ...sourceView(raw, "lspa"), products: raw.lspa.filter((p) => p.latestTonnes !== null) },
    vegetation: { ...sourceView(raw, "ndvi"), ...satelliteId(raw.sources.ndvi), points: raw.ndvi, compositeDates },
  };
}
