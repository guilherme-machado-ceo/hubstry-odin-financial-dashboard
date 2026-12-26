#!/usr/bin/env python3
# ============================================================
# ODIN Agro — coleta semanal de dados abertos do agro (sem chave)
# ------------------------------------------------------------
# 1. IBGE/SIDRA, tabela 6588 (LSPA): últimas 13 estimativas mensais da
#    produção da safra, para os principais produtos.
# 2. NASA MODIS MOD13Q1 via ORNL DAAC: NDVI (índice de vegetação) da
#    composição de 16 dias mais recente e da mesma janela do ano anterior,
#    em pontos do cinturão de grãos.
#    Série encerrada em 1/12/2026 (fim das observações do satélite Terra).
# As fontes são independentes: se uma falha, a outra é publicada e a que falhou
# mantém o último valor válido, com a data original. Se as duas falham, nada é gravado.
# Gate determinístico (agro_core.validate); só grava o JSON se passar.
#
# Uso: python3 scripts/agro/fetch_agro.py
# Env: ODIN_DATA_DIR (padrão public/data)
# Só biblioteca padrão do Python: sem dependências.
# ============================================================
from __future__ import annotations

import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agro_core as core  # noqa: E402

OUT_DIR = Path(os.environ.get("ODIN_DATA_DIR", "public/data"))
OUT_FILE = OUT_DIR / "agro.json"
SIDRA_URL = (
    "https://apisidra.ibge.gov.br/values/t/6588/n1/all/v/35/p/last%2013/c48/"
    + ",".join(core.LSPA_PRODUCTS)
)
ORNL_BASE = "https://modis.ornl.gov/rst/api/v1/MOD13Q1"
HTTP_ATTEMPTS = 2
HTTP_WAIT_S = 10
HTTP_TIMEOUT_S = 60
USER_AGENT = "ODIN-Hubstry/1.0 (+https://odin.hubstry.dev)"


def log(msg: str) -> None:
    print(f"[agro] {msg}", flush=True)


def http_json(url: str):
    last: Exception | None = None
    for attempt in range(1, HTTP_ATTEMPTS + 1):
        try:
            req = urllib.request.Request(
                url, headers={"Accept": "application/json", "User-Agent": USER_AGENT}
            )
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_S) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as err:  # rede, 4xx/5xx, JSON inválido
            last = err
            if attempt < HTTP_ATTEMPTS:
                log(f"tentativa {attempt} falhou ({err}); nova tentativa em {HTTP_WAIT_S}s")
                time.sleep(HTTP_WAIT_S)
    raise RuntimeError(f"GET falhou: {url} — {last}")


def fetch_lspa() -> list[dict]:
    log("IBGE/SIDRA tabela 6588 (LSPA)")
    rows = http_json(SIDRA_URL)
    return core.parse_lspa(rows)


def fetch_ndvi_point(pt: dict) -> dict:
    q = urllib.parse.urlencode({"latitude": pt["lat"], "longitude": pt["lon"]})
    dates = http_json(f"{ORNL_BASE}/dates?{q}")["dates"]
    latest = dates[-1]
    modis_date = latest["modis_date"]  # ex.: A2026305
    prev_modis = f"A{int(modis_date[1:5]) - 1}{modis_date[5:]}"
    prev = next((d for d in dates if d["modis_date"] == prev_modis), None)

    def subset(md: str) -> float | None:
        params = urllib.parse.urlencode(
            {
                "latitude": pt["lat"],
                "longitude": pt["lon"],
                "band": "250m_16_days_NDVI",
                "startDate": md,
                "endDate": md,
                "kmAboveBelow": 1,
                "kmLeftRight": 1,
            }
        )
        data = http_json(f"{ORNL_BASE}/subset?{params}")
        pixels = data["subset"][0]["data"] if data.get("subset") else []
        return core.ndvi_from_pixels(pixels)

    current = subset(modis_date)
    previous_year = subset(prev_modis) if prev else None
    return {
        "id": pt["id"],
        "name": pt["name"],
        "lat": pt["lat"],
        "lon": pt["lon"],
        "compositeDate": latest["calendar_date"],
        "previousYearDate": prev["calendar_date"] if prev else None,
        "current": current,
        "previousYear": previous_year,
        "anomaly": core.ndvi_anomaly(current, previous_year),
    }


def fetch_ndvi() -> list[dict]:
    out, errors = [], []
    for pt in core.NDVI_POINTS:
        log(f"MODIS NDVI {pt['name']}")
        try:
            out.append(fetch_ndvi_point(pt))
        except Exception as err:  # um ponto falho não derruba os demais; o gate decide
            log(f"  falhou: {err}")
            errors.append(str(err))
            out.append({"id": pt["id"], "name": pt["name"], "lat": pt["lat"], "lon": pt["lon"],
                        "compositeDate": None, "previousYearDate": None,
                        "current": None, "previousYear": None, "anomaly": None})
    if len(errors) == len(core.NDVI_POINTS):
        raise RuntimeError(errors[0])
    return out


FETCHERS = {"lspa": fetch_lspa, "ndvi": fetch_ndvi}


def read_previous() -> dict | None:
    try:
        payload = json.loads(OUT_FILE.read_text(encoding="utf-8"))
        return payload if payload["generatedAt"] else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def collect(name: str, previous: dict | None) -> tuple[list[dict], str | None, str | None]:
    """Devolve (dados, data da consulta, motivo da falha). Data None = consulta desta coleta."""
    kept, when = core.last_valid(previous, name)
    try:
        fresh = FETCHERS[name]()
        problems = core.validate_block(name, fresh) + core.regressions(name, fresh, kept)
    except Exception as err:  # uma fonte nunca derruba a outra
        problems = [str(err)]
    if not problems:
        return fresh, None, None
    return kept, when, "; ".join(problems[:3])


def report_unavailable(failures: dict[str, str]) -> None:
    for name, reason in failures.items():
        print(f"SKIP agro.{name}: {reason}", flush=True)  # formato lido por infra/odin como falha parcial
        if os.environ.get("GITHUB_ACTIONS"):
            print(f"::warning::agro/{name} sem resposta válida; mantido o último valor publicado", flush=True)


def describe(name: str, failed: bool) -> dict:
    return {**core.SOURCES[name], "status": core.UNAVAILABLE if failed else core.OK}


def build(previous: dict | None) -> tuple[dict, dict[str, str]]:
    blocks = {name: collect(name, previous) for name in FETCHERS}
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    failures = {name: reason for name, (_, _, reason) in blocks.items() if reason}
    dates = {name: when if name in failures else now for name, (_, when, _) in blocks.items()}
    sources = {name: describe(name, name in failures) for name in blocks}
    data = {name: rows for name, (rows, _, _) in blocks.items()}
    return {"schemaVersion": core.SCHEMA_VERSION, "generatedAt": now, "retrievedAt": dates, "sources": sources, **data}, failures


def main() -> int:
    payload, failures = build(read_previous())
    errors = core.validate(payload)
    if errors:
        log(f"BLOQUEADO — {len(errors)} problema(s); nada foi gravado:")
        for e in [*errors, *failures.values()]:
            log(f"  - {e}")
        return 1
    report_unavailable(failures)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    log(f"PASS — gravado {OUT_FILE}")
    for p in payload["lspa"]:
        log(f"  LSPA {p['latestPeriod']} {p['name']}: {p['latestTonnes']} t (revisão {p['changeVsPreviousEstimatePct']}%)")
    for pt in payload["ndvi"]:
        log(f"  NDVI {pt['name']} {pt['compositeDate']}: {pt['current']} vs {pt['previousYear']} (anomalia {pt['anomaly']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
