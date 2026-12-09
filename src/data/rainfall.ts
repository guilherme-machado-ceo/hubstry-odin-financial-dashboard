// ============================================================
// ODIN — Chuva por estação (CL-01, piloto RJ): tipos e funções puras.
// O snapshot public/data/rainfall-rj.json é gravado pelo workflow
// rainfall.yml (UNIPLU-BR via pyuniplu). Série histórica, não alerta.
// ============================================================

export interface RainNormal { m: number; mm: number; yearsValid: number; }

export interface RainStation {
  code: string;
  name: string;
  network: string | null;
  responsible: string | null;
  lat: number | null;
  lon: number | null;
  monthsValid: number;
  normal: RainNormal[];
  p: (number | null)[];
  anom: (number | null)[];
  anomPct: (number | null)[];
}

export interface RainSnapshot {
  schemaVersion: number;
  generatedAt: string;
  dataset: { name: string; doi: string; url: string; license: string; citation: string; qualityControl: string };
  library: { name: string; version: string; url?: string };
  scope: {
    uf: string; seriesStart: string; seriesEnd: string; networks: string[];
    stationsEvaluated: number; dailyStationsEvaluated: number; stationsEligible: number;
    subDailyExcluded?: number; unknownResolutionExcluded?: number;
  };
  method: { reference: string; monthRule: string; normalRule: string };
  stations: RainStation[];
  disclaimer: { pt: string; en: string };
  attribution: string;
}

export interface RainMonth {
  ym: string;
  p: number | null;
  normal: number;
  anom: number | null;
  anomPct: number | null;
}

const ymToIndex = (start: string, ym: string) => {
  const [sy, sm] = start.split("-").map(Number);
  const [y, m] = ym.split("-").map(Number);
  return (y - sy) * 12 + (m - sm);
};

const indexToYm = (start: string, i: number) => {
  const [sy, sm] = start.split("-").map(Number);
  const t = sy * 12 + (sm - 1) + i;
  return `${Math.floor(t / 12)}-${String((t % 12) + 1).padStart(2, "0")}`;
};

const isObj = (x: unknown): x is Record<string, unknown> => typeof x === "object" && x !== null && !Array.isArray(x);
const isStr = (x: unknown): x is string => typeof x === "string" && x.trim().length > 0;
const isNum = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x);
const isYm = (x: unknown) => isStr(x) && /^\d{4}-(0[1-9]|1[0-2])$/.test(x);
const isNumOrNull = (x: unknown) => x === null || isNum(x);
const isNullableStr = (x: unknown) => x === null || x === undefined || typeof x === "string";

function isNormal(n: unknown, i: number): boolean {
  return isObj(n) && n.m === i + 1 && isNum(n.mm) && n.mm >= 0 && Number.isInteger(n.yearsValid) && (n.yearsValid as number) >= 0;
}

function isStation(st: unknown, n: number): boolean {
  if (!isObj(st) || !isStr(st.code) || !isStr(st.name) || !isNullableStr(st.network) || !isNullableStr(st.responsible)) return false;
  if (!Number.isInteger(st.monthsValid) || !Array.isArray(st.normal) || st.normal.length !== 12) return false;
  if (!st.normal.every(isNormal)) return false;
  const series = [st.p, st.anom, st.anomPct];
  if (!series.every((a) => Array.isArray(a) && a.length === n && a.every(isNumOrNull))) return false;
  return (st.p as (number | null)[]).every((v) => v === null || v >= 0);
}

/**
 * Valida a estrutura que a interface consome (CL01 P1): metadados do dataset,
 * avisos PT/EN, escopo, método e cada estação (normais e séries). Sem snapshot
 * válido, a seção não aparece (CL01-R06) — nunca quebra a página.
 */
export function isRainSnapshot(x: unknown): x is RainSnapshot {
  if (!isObj(x) || x.schemaVersion !== 1 || !isStr(x.generatedAt) || !isStr(x.attribution)) return false;
  const { dataset, disclaimer, scope, method, stations } = x;
  if (!isObj(dataset) || !isStr(dataset.url) || !/^https:\/\//.test(dataset.url) || !isStr(dataset.license) || !isStr(dataset.citation)) return false;
  if (!isObj(disclaimer) || !isStr(disclaimer.pt) || !isStr(disclaimer.en)) return false;
  if (!isObj(method) || !isStr(method.reference)) return false;
  if (!isObj(scope) || !isYm(scope.seriesStart) || !isYm(scope.seriesEnd)) return false;
  if (!["stationsEvaluated", "dailyStationsEvaluated", "stationsEligible"].every((k) => Number.isInteger(scope[k]))) return false;
  if (!Array.isArray(stations) || stations.length === 0 || scope.stationsEligible !== stations.length) return false;
  const n = ymToIndex(scope.seriesStart as string, scope.seriesEnd as string) + 1;
  if (!Number.isInteger(n) || n <= 0) return false;
  return stations.every((st) => isStation(st, n));
}

/**
 * Últimos `n` meses-CALENDÁRIO consecutivos até o fim da série (CL01-R04).
 * Mês inválido fica com p/anom/anomPct = null: o gráfico interrompe a linha
 * nesse ponto, em vez de saltar para o mês válido seguinte.
 */
export function lastCalendarMonths(snap: RainSnapshot, st: RainStation, n = 24): RainMonth[] {
  const total = st.p.length;
  const from = Math.max(0, total - n);
  const out: RainMonth[] = [];
  for (let i = from; i < total; i += 1) {
    const ym = indexToYm(snap.scope.seriesStart, i);
    const month = Number(ym.slice(5, 7));
    out.push({ ym, p: st.p[i], normal: st.normal[month - 1].mm, anom: st.anom[i], anomPct: st.anomPct[i] });
  }
  return out;
}
