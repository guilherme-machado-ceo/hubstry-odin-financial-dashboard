import { useEffect, useState } from "react";
import { fetchSnapshot, type SnapshotResult } from "./api";
import { DAY_MS, PTAX_RESERVE, validQuotes, type Quotes, type PartialQuotes } from "./quotes";
import { openMarkets } from "../data/openMarkets";

const fallback: Quotes = {
  brent: openMarkets.oil.brent?.latest ?? { date: "", value: 0 },
  wti: openMarkets.oil.wti?.latest ?? { date: "", value: 0 },
  ptax: PTAX_RESERVE,
};
export const QUOTE_RESERVE: SnapshotResult<Quotes> = {
  data: fallback, origin: "fallback", freshness: "unknown", updatedAt: null,
};
let pending: Promise<SnapshotResult<PartialQuotes>> | undefined;
function load() {
  pending ??= fetchSnapshot<PartialQuotes>("quotes.json", {}, validQuotes, 4 * DAY_MS);
  return pending;
}
export function useDailyQuotes(enabled = true) {
  const [snapshot, setSnapshot] = useState<SnapshotResult<PartialQuotes>>({ ...QUOTE_RESERVE, data: {} });
  useEffect(() => {
    if (!enabled) return;
    let active = true;
    void load().then(value => { if (active) setSnapshot(value); });
    return () => { active = false; };
  }, [enabled]);
  return { ...snapshot, data: { ...fallback, ...snapshot.data }, origins: quoteOrigins(snapshot.data) };
}

function quoteOrigins(data: PartialQuotes) {
  const origin = (key: keyof Quotes) => data[key] ? "snapshot" as const : "fallback" as const;
  return { brent: origin("brent"), wti: origin("wti"), ptax: origin("ptax") };
}
