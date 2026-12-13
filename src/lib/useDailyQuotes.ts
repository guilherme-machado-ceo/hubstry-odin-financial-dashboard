import { useEffect, useState } from "react";
import { fetchSnapshot, type SnapshotResult } from "./api";
import { DAY_MS, PTAX_RESERVE, validQuotes, type Quotes } from "./quotes";
import { openMarkets } from "../data/openMarkets";

const fallback: Quotes = {
  brent: openMarkets.oil.brent?.latest ?? { date: "", value: 0 },
  wti: openMarkets.oil.wti?.latest ?? { date: "", value: 0 },
  ptax: PTAX_RESERVE,
};
export const QUOTE_RESERVE: SnapshotResult<Quotes> = {
  data: fallback, origin: "fallback", freshness: "unknown", updatedAt: null,
};
let pending: Promise<SnapshotResult<Quotes>> | undefined;
function load() {
  pending ??= fetchSnapshot("quotes.json", fallback, validQuotes, 4 * DAY_MS);
  return pending;
}
export function useDailyQuotes(enabled = true) {
  const [snapshot, setSnapshot] = useState(QUOTE_RESERVE);
  useEffect(() => {
    if (!enabled) return;
    let active = true;
    void load().then(value => { if (active) setSnapshot(value); });
    return () => { active = false; };
  }, [enabled]);
  return snapshot;
}
