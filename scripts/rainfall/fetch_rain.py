#!/usr/bin/env python3
# ============================================================
# ODIN Rainfall (CL-01) — série histórica de chuva por estação, piloto RJ
# ------------------------------------------------------------
# 1. lê o UNIPLU-BR com o pyuniplu, estado RJ, ano a ano (1991 até o fim
#    da série), sem baixar o dataset nacional;
# 2. registra o esquema real recebido e salva uma amostra (fixture) para
#    conferência;
# 3. classifica cada estação pela resolução DECLARADA (time_step): só entra
#    quem tem 1440 min; sub-diárias e de resolução desconhecida são
#    excluídas e contadas à parte (sem inferência a partir das datas);
# 4. entrega os registros ao núcleo (rain_core): integridade, totais mensais
#    (WMO-No. 1203), normal 1991–2020 e anomalia;
# 5. gate determinístico; só grava o JSON se passar. Falha nunca
#    sobrescreve o arquivo anterior.
#
# Série HISTÓRICA: não é monitoramento em tempo real nem alerta.
# Uso: python3 scripts/rainfall/fetch_rain.py
# Env: ODIN_DATA_DIR (padrão public/data), RAIN_END_YEAR (padrão 2025),
#      RAIN_REPORT_DIR (padrão rainfall-report)
# ============================================================
from __future__ import annotations

import inspect
import json
import os
import sys
import time
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rain_core as core  # noqa: E402

OUT_DIR = Path(os.environ.get("ODIN_DATA_DIR", "public/data"))
OUT_FILE = OUT_DIR / "rainfall-rj.json"
REPORT_DIR = Path(os.environ.get("RAIN_REPORT_DIR", "rainfall-report"))
END_YEAR = int(os.environ.get("RAIN_END_YEAR", "2025"))
ATTEMPTS = 2
WAIT_S = 15

# Nomes documentados no repositório LARHENA/UNIPLU-BR (table_info e table_data),
# conferidos na primeira execução do PR #82, com alternativas defensivas.
COLS = {
    "code": ["gauge_code", "code", "station", "station_code", "codigo"],
    "datetime": ["datetime", "date", "time", "timestamp", "data"],
    "value": ["rain_mm", "rain", "precipitation", "prec", "chuva"],
    "time_step": ["time_step", "timestep", "time_step_min"],
    "network": ["network", "rede"],
    "responsible": ["responsible", "operator", "responsavel"],
    "name": ["city", "name", "municipio"],
    "state": ["state", "uf"],
    "lat": ["lat", "latitude"],
    "lon": ["long", "lon", "longitude"],
}
META_ROLES = ("code", "time_step", "network", "responsible", "name", "state", "lat", "lon")


def log(msg: str) -> None:
    print(f"[rain] {msg}", flush=True)


def pick(columns, role):
    low = {str(c).lower(): c for c in columns}
    return next((low[c] for c in COLS[role] if c in low), None)


# ── Leitura ───────────────────────────────────────────────────────────────────

def frames_from(result) -> list:
    """O retorno do pyuniplu (UniploResult) é iterável de DataFrames; aceita
    também DataFrame único ou dict."""
    import pandas as pd

    if isinstance(result, pd.DataFrame):
        return [result]
    if isinstance(result, dict):
        result = list(result.values())
    if isinstance(result, (list, tuple)):
        return [r for r in result if isinstance(r, pd.DataFrame)]
    raise TypeError(f"retorno inesperado do pyuniplu: {type(result).__name__}")


def split_frames(frames):
    """Separa a tabela de séries (chuva + data) da de metadados (time_step)."""
    data = next((f for f in frames if pick(f.columns, "value") is not None and pick(f.columns, "datetime") is not None), None)
    info = next((f for f in frames if f is not data and pick(f.columns, "time_step") is not None), None)
    if data is None:
        raise ValueError(f"nenhuma tabela com colunas de chuva e data; colunas: {[list(f.columns) for f in frames]}")
    return data, info


def read_year(reader, year: int):
    last = None
    for attempt in range(1, ATTEMPTS + 1):
        try:
            return reader([core.UF], [year])
        except Exception as err:  # rede, Zenodo, parsing
            last = err
            if attempt < ATTEMPTS:
                log(f"{year}: tentativa {attempt} falhou ({err}); nova tentativa em {WAIT_S}s")
                time.sleep(WAIT_S)
    raise RuntimeError(f"{year}: falha ao ler o UNIPLU-BR ({last})")


def describe_schema(result, frames) -> dict:
    return {
        "returnType": type(result).__name__,
        "frames": [{"columns": [str(c) for c in f.columns], "dtypes": {str(k): str(v) for k, v in f.dtypes.items()},
                    "rows": int(len(f))} for f in frames],
    }


# ── Metadados e resolução ─────────────────────────────────────────────────────

def _num(v):
    try:
        return round(float(v), 5)
    except (TypeError, ValueError):
        return None


def station_meta(row: dict) -> dict:
    return {
        "code": str(row.get("code")),
        "name": f"{row.get('name')} ({row.get('state')})" if row.get("name") else None,
        "network": row.get("network"),
        "responsible": row.get("responsible"),
        "lat": _num(row.get("lat")),
        "lon": _num(row.get("lon")),
        "time_step": row.get("time_step"),
    }


def register_metas(info, metas: dict) -> None:
    """Metadados por estação. Sem tabela de metadados, nenhuma estação tem
    resolução confirmada (todas ficam 'unknown')."""
    if info is None:
        return
    roles = {r: pick(info.columns, r) for r in META_ROLES}
    if roles["code"] is None:
        raise ValueError(f"metadados sem coluna de estação: {list(info.columns)}")
    cols = [c for c in roles.values() if c is not None]
    for row in info[cols].drop_duplicates(subset=[roles["code"]]).to_dict("records"):
        norm = {r: row.get(c) for r, c in roles.items() if c is not None}
        metas.setdefault(str(norm["code"]), station_meta(norm))


def classify_codes(codes, metas: dict, classes: dict) -> set:
    """Classifica pela resolução declarada; devolve só as diárias confirmadas."""
    daily = set()
    for code in codes:
        cls = core.classify_resolution(metas.get(code, {}).get("time_step"))
        classes.setdefault(code, cls)
        if cls == "daily":
            daily.add(code)
    return daily


# ── Coleta ────────────────────────────────────────────────────────────────────

class Collector:
    def __init__(self):
        self.records: dict[str, list] = {}
        self.metas: dict[str, dict] = {}
        self.classes: dict[str, str] = {}
        self.years: dict = {}
        self.schema = None
        self.fixture_written = False

    def add_year(self, year: int, result) -> None:
        ty = time.time()
        frames = frames_from(result)
        data, info = split_frames(frames)
        if self.schema is None:
            self.schema = describe_schema(result, frames)
            log(f"esquema real: {json.dumps(self.schema, ensure_ascii=False)}")
        c_code, c_dt, c_val = (pick(data.columns, r) for r in ("code", "datetime", "value"))
        if c_code is None:
            raise ValueError(f"tabela de séries sem coluna de estação: {list(data.columns)}")
        register_metas(info, self.metas)
        codes_year = set(data[c_code].astype(str).unique())
        daily = classify_codes(codes_year, self.metas, self.classes)
        sub = data[data[c_code].astype(str).isin(daily)]
        self._write_fixture(sub, info, c_code)
        for code, dt, val in zip(sub[c_code].astype(str), sub[c_dt], sub[c_val]):
            self.records.setdefault(code, []).append((dt, None if val != val else val))
        self.years[year] = {"rows": int(len(data)), "dailyRows": int(len(sub)), "stations": len(codes_year),
                            "seconds": round(time.time() - ty, 1)}
        log(f"{year}: {len(data)} linhas, {len(sub)} diárias, {len(codes_year)} estações ({self.years[year]['seconds']} s)")

    def _write_fixture(self, sub, info, c_code) -> None:
        if self.fixture_written or not len(sub):
            return
        sample = sub.head(400)
        sample.to_csv(REPORT_DIR / "fixture-uniplu-rj.csv", index=False)
        if info is not None:
            ic = pick(info.columns, "code")
            info[info[ic].astype(str).isin(set(sample[c_code].astype(str)))].to_csv(
                REPORT_DIR / "fixture-uniplu-rj-info.csv", index=False)
        self.fixture_written = True

    def classification(self) -> dict:
        out = {"daily": 0, "subdaily": 0, "unknown": 0}
        for cls in self.classes.values():
            out[cls] += 1
        return out


# ── Montagem ──────────────────────────────────────────────────────────────────

def clean_all(records: dict):
    """Integridade por estação (CL01 P2) e total agregado."""
    integrity = core.empty_integrity()
    per_station, cleaned, last_day = {}, {}, None
    for code, recs in records.items():
        days, counts = core.clean_daily(recs)
        per_station[code] = counts
        for k, v in counts.items():
            integrity[k] += v
        cleaned[code] = days
        valid = [d for d, v in days.items() if v is not None]
        if valid:
            last_day = max(valid) if last_day is None else max(last_day, max(valid))
    if last_day is None:
        raise ValueError("nenhum registro diário válido")
    return cleaned, integrity, per_station, last_day


def build(col: Collector, version: str):
    cleaned, integrity, per_station, last_day = clean_all(col.records)
    end_y, end_m = last_day.year, last_day.month
    stations = []
    for code, days in cleaned.items():
        meta = dict(col.metas.get(code, {"code": code}))
        meta.pop("time_step", None)
        st = core.build_station(meta, days, end_y, end_m)
        if st:
            stations.append(st)
    cls = col.classification()
    payload = core.build_payload(
        stations,
        generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        end_ym=f"{end_y:04d}-{end_m:02d}",
        evaluated=len(col.classes),
        daily_evaluated=len(col.records),
        integrity=integrity,
        library={"name": "pyuniplu", "version": version, "url": "https://pypi.org/project/pyuniplu/"},
        networks=sorted({str(s["network"]) for s in stations if s.get("network")}),
        sub_daily_excluded=cls["subdaily"],
        unknown_resolution_excluded=cls["unknown"],
    )
    return payload, integrity, per_station, cls


def write_report(report: dict, payload: dict, errors: list, text: str, per_station: dict, cls: dict,
                 integrity: dict, t0: float) -> None:
    hotspots = core.integrity_hotspots(per_station)
    report["result"] = {
        "classification": cls,
        "stationsEvaluated": payload["scope"]["stationsEvaluated"],
        "dailyStationsEvaluated": payload["scope"]["dailyStationsEvaluated"],
        "stationsEligible": payload["scope"]["stationsEligible"],
        "seriesEnd": payload["scope"]["seriesEnd"],
        "integrity": integrity,
        "integrityHotspots": hotspots,
        "jsonBytes": len(text.encode("utf-8")),
        "totalSeconds": round(time.time() - t0, 1),
        "gateErrors": errors[:60],
    }
    report["integrityByStation"] = {c: v for c, v in sorted(per_station.items())
                                    if v["duplicatesDropped"] or v["conflictingDays"]}
    (REPORT_DIR / "run-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    summary = {k: v for k, v in report["result"].items() if k != "integrityHotspots"}
    log(f"resultado: {json.dumps(summary, ensure_ascii=False)}")
    log(f"concentração de duplicidades e conflitos por estação: {json.dumps(hotspots, ensure_ascii=False)}")


def main() -> int:
    t0 = time.time()
    import pyuniplu  # dependência só do job de coleta

    reader = getattr(pyuniplu, "read_UNIPLU_BR")
    version = metadata.version("pyuniplu")
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    col = Collector()
    for year in range(core.REF_START, END_YEAR + 1):
        col.add_year(year, read_year(reader, year))

    payload, integrity, per_station, cls = build(col, version)
    errors = core.validate(payload)
    text = core.dumps(payload) if not errors else ""
    report = {
        "pyuniplu": {"version": version, "read_UNIPLU_BR": str(inspect.signature(reader))},
        "schema": col.schema,
        "years": col.years,
    }
    write_report(report, payload, errors, text, per_station, cls, integrity, t0)
    if errors:
        log(f"BLOQUEADO — {len(errors)} problema(s); nada foi gravado.")
        for e in errors[:30]:
            log(f"  - {e}")
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(text)
    log(f"PASS — {OUT_FILE} ({payload['scope']['stationsEligible']} elegíveis; classificação {cls})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
