import { useEffect, useState } from "react";
import { fetchSnapshot, fetchJson, type SnapshotResult } from "@/lib/api";
import { FALLBACK_DATE, FALLBACK_CRYPTO, FALLBACK_STABLECOINS, FALLBACK_RWA } from "@/data/blockchainData";
import type { CryptoAsset, StablecoinData, RwaData, MempoolFees } from "@/data/blockchainData";
import { pendingOrigin, settledOrigin, type DataOrigin } from "@/lib/dataOrigin";
import { onlyCarbonProtocols } from "@/lib/tokenizedCarbon";
import { validCrypto, validStables, validRwa } from "@/lib/snapshotValidators";

export function useBlockchainData() {
  const [crypto, setCrypto] = useState<CryptoAsset[]>(FALLBACK_CRYPTO);
  const [stables, setStables] = useState<StablecoinData>(FALLBACK_STABLECOINS);
  const [rwaData, setRwaData] = useState<RwaData>(FALLBACK_RWA);
  const [fees, setFees] = useState<MempoolFees | null>(null);
  const [blockHeight, setBlockHeight] = useState<number | null>(null);
  const [origins, setOrigins] = useState<Record<string, DataOrigin>>({
    crypto: pendingOrigin(FALLBACK_DATE), stablecoins: pendingOrigin(FALLBACK_DATE), RWA: pendingOrigin(FALLBACK_DATE),
  });
  const record = (key: string, res: SnapshotResult<unknown>) => setOrigins(prev => ({ ...prev, [key]: settledOrigin(res, FALLBACK_DATE) }));

  useEffect(() => {
    // Snapshots diários (DefiLlama via GitHub Actions)
    fetchSnapshot<{ assets: CryptoAsset[] }>("crypto-market.json", { assets: FALLBACK_CRYPTO }, validCrypto, 36 * 3600000)
      .then((res) => { setCrypto(res.data.assets); record("crypto", res); });
    fetchSnapshot<StablecoinData>("stablecoins.json", FALLBACK_STABLECOINS, validStables, 48 * 3600000)
      .then((res) => { setStables(res.data); record("stablecoins", res); });
    fetchSnapshot<RwaData>("rwa-protocols.json", FALLBACK_RWA, validRwa, 48 * 3600000)
      .then((res) => { setRwaData({ ...res.data, tokenizedCarbon: onlyCarbonProtocols(res.data.tokenizedCarbon) }); record("RWA", res); });
    // Live on-chain (mempool.space — CORS livre, sem chave)
    fetchJson<MempoolFees>("https://mempool.space/api/v1/fees/recommended")
      .then((f) => { if (f && Number.isFinite(f.fastestFee)) setFees(f); })
      .catch(() => {});
    fetchJson<number>("https://mempool.space/api/blocks/tip/height")
      .then((h) => { if (Number.isInteger(h) && h > 0) setBlockHeight(h); })
      .catch(() => {});
  }, []);

  return { crypto, stables, rwaData, fees, blockHeight, origins };
}
