import { validArchiveSeries } from "./snapshotValidators.ts";
import { isJsonResponse } from "./api.ts";

export interface ClimateData {
  city: string; cityPt: string; country: string; flag: string;
  tempAnomaly: number; precipAnomaly: number; riskScore: number; type: string;
}

export const CLIMATE_STATIONS = [
  { city: "Beijing", cityPt: "Pequim", country: "China", flag: "CN", lat: 39.9, lon: 116.4 },
  { city: "Moscow", cityPt: "Moscou", country: "Russia", flag: "RU", lat: 55.8, lon: 37.6 },
  { city: "Mumbai", cityPt: "Bombaim", country: "India", flag: "IN", lat: 19.1, lon: 72.9 },
  { city: "Brasilia", cityPt: "Brasilia", country: "Brazil", flag: "BR", lat: -15.8, lon: -47.9 },
  { city: "Johannesburg", cityPt: "Joanesburgo", country: "South Africa", flag: "ZA", lat: -26.2, lon: 28.0 },
  { city: "Istanbul", cityPt: "Istambul", country: "Turkey", flag: "TR", lat: 41.0, lon: 28.9 },
  { city: "Warsaw", cityPt: "Varsovia", country: "Poland", flag: "PL", lat: 52.2, lon: 21.0 },
  { city: "Shanghai", cityPt: "Xangai", country: "China", flag: "CN2", lat: 31.2, lon: 121.5 },
];

export const FALLBACK_CLIMATE: ClimateData[] = [
  { city: "Beijing", cityPt: "Pequim", country: "China", flag: "CN", tempAnomaly: 1.8, precipAnomaly: -15, riskScore: 45, type: "heat" },
  { city: "Moscow", cityPt: "Moscou", country: "Russia", flag: "RU", tempAnomaly: 2.4, precipAnomaly: -22, riskScore: 55, type: "drought" },
  { city: "Mumbai", cityPt: "Bombaim", country: "India", flag: "IN", tempAnomaly: 1.2, precipAnomaly: 18, riskScore: 65, type: "flood" },
  { city: "Brasilia", cityPt: "Brasilia", country: "Brazil", flag: "BR", tempAnomaly: 1.5, precipAnomaly: -30, riskScore: 72, type: "drought" },
  { city: "Johannesburg", cityPt: "Joanesburgo", country: "South Africa", flag: "ZA", tempAnomaly: 1.1, precipAnomaly: -12, riskScore: 38, type: "heat" },
  { city: "Istanbul", cityPt: "Istambul", country: "Turkey", flag: "TR", tempAnomaly: 1.9, precipAnomaly: -18, riskScore: 48, type: "drought" },
  { city: "Warsaw", cityPt: "Varsovia", country: "Poland", flag: "PL", tempAnomaly: 2.1, precipAnomaly: 8, riskScore: 35, type: "heat" },
  { city: "Shanghai", cityPt: "Xangai", country: "China", flag: "CN2", tempAnomaly: 1.6, precipAnomaly: 25, riskScore: 58, type: "flood" },
];

function getHistoricalAvg(city: string): number {
  const avgs: Record<string, number> = { Beijing: 12.5, Moscow: 5.8, Mumbai: 27.2, Brasilia: 21.4, Johannesburg: 16.2, Istanbul: 14.9, Warsaw: 8.6, Shanghai: 17.1 };
  return avgs[city] || 15;
}
function getHistoricalPrecip(city: string): number {
  const precips: Record<string, number> = { Beijing: 577, Moscow: 707, Mumbai: 2160, Brasilia: 1550, Johannesburg: 713, Istanbul: 819, Warsaw: 550, Shanghai: 1166 };
  return precips[city] || 700;
}
function calculateRiskScore(tempAnomaly: number, precipAnomaly: number): number {
  return Math.min(Math.abs(tempAnomaly) * 20 + Math.min(Math.abs(precipAnomaly) * 0.8, 50), 100);
}

function assertArchiveResponse(res: Response): void {
  if (!res.ok || !isJsonResponse(res)) throw new Error("Invalid archive response");
}

function extractSeries(json: { daily?: { temperature_2m_mean?: unknown; precipitation_sum?: unknown } }): { temps: number[]; precips: number[] } {
  const temps = json.daily?.temperature_2m_mean || [];
  const precips = json.daily?.precipitation_sum || [];
  if (!validArchiveSeries(temps, precips)) throw new Error("Invalid archive data");
  return { temps: temps as number[], precips: precips as number[] };
}

async function readArchive(res: Response): Promise<{ temps: number[]; precips: number[] }> {
  assertArchiveResponse(res);
  return extractSeries(await res.json());
}

function classifyRisk(score: number, precip: number): string {
  if (score > 60) return precip > 10 ? "flood" : "drought";
  return score > 40 ? "heat" : "normal";
}

async function fetchStation(station: typeof CLIMATE_STATIONS[number], startDate: string, endDate: string, fetcher: typeof fetch): Promise<ClimateData> {
  const res = await fetcher(
    `https://archive-api.open-meteo.com/v1/archive?latitude=${station.lat}&longitude=${station.lon}&start_date=${startDate}&end_date=${endDate}&daily=temperature_2m_mean,precipitation_sum&timezone=auto`,
    { signal: AbortSignal.timeout(5000) }
  );
  const { temps, precips } = await readArchive(res);
  const avgTemp = temps.reduce((a: number, b: number) => a + b, 0) / temps.length;
  const totalPrecip = precips.reduce((a: number, b: number) => a + b, 0);
  const tempAnomaly = avgTemp - getHistoricalAvg(station.city);
  const precipAnomaly = ((totalPrecip - getHistoricalPrecip(station.city)) / getHistoricalPrecip(station.city)) * 100;
  const riskScore = calculateRiskScore(tempAnomaly, precipAnomaly);
  return {
    city: station.city, cityPt: station.cityPt, country: station.country, flag: station.flag,
    tempAnomaly: Math.round(tempAnomaly * 10) / 10,
    precipAnomaly: Math.round(precipAnomaly),
    riskScore: Math.round(riskScore),
    type: classifyRisk(riskScore, precipAnomaly),
  };

}

export async function loadClimate(locale: string, fetcher: typeof fetch = fetch, now: Date = new Date()) {
  try {
    const results: ClimateData[] = [];
    const successful: string[] = [];
    const endDate = new Date(now);
    endDate.setDate(endDate.getDate() - 5);
    const startDate = new Date(endDate);
    startDate.setFullYear(startDate.getFullYear() - 1);
    const fmtDate = (d: Date) => d.toISOString().slice(0, 10);
    for (let i = 0; i < CLIMATE_STATIONS.length; i += 3) {
      const batch = CLIMATE_STATIONS.slice(i, i + 3);
      const settled = await Promise.allSettled(batch.map(station =>
        fetchStation(station, fmtDate(startDate), fmtDate(endDate), fetcher)));
      settled.forEach((entry, index) => {
        const station = batch[index];
        if (entry.status === "fulfilled") {
          results.push(entry.value);
          successful.push(station.city);
        } else {
          const fallback = FALLBACK_CLIMATE.find(c => c.city === station.city);
          if (fallback) results.push(fallback);
        }
      });
    }
    if (!results.length) return null;
    return { results, successful, lastUpdated: now.toLocaleString(locale === "pt" ? "pt-BR" : "en-US") };
  } catch {
    return null;
  }
}
