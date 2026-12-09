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

/** Valida o mínimo para renderizar. Sem snapshot válido, a seção não aparece (CL01-R06). */
export function isRainSnapshot(x: unknown): x is RainSnapshot {
  const s = x as RainSnapshot;
  if (!s || s.schemaVersion !== 1 || !s.scope || !Array.isArray(s.stations) || s.stations.length === 0) return false;
  const n = ymToIndex(s.scope.seriesStart, s.scope.seriesEnd) + 1;
  if (!Number.isFinite(n) || n <= 0) return false;
  return s.stations.every(
    (st) => st && Array.isArray(st.normal) && st.normal.length === 12 &&
      [st.p, st.anom, st.anomPct].every((a) => Array.isArray(a) && a.length === n),
  );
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
