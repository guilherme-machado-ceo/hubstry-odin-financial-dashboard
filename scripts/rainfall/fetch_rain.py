#!/usr/bin/env python3
# ============================================================
# ODIN Rainfall (CL-01) — série histórica de chuva por estação, piloto RJ
# ------------------------------------------------------------
# 1. lê o UNIPLU-BR com o pyuniplu, estado RJ, ano a ano (1991 até o fim
#    da série), sem baixar o dataset nacional;
# 2. registra o esquema real recebido e salva uma amostra (fixture) para
#    conferência;
# 3. fica só com estações diárias (time_step = 1440 min) e entrega os
#    registros ao núcleo (rain_core), que faz integridade, totais mensais
#    (WMO-No. 1203), normal 1991–2020 e anomalia;
# 4. gate determinístico; só grava o JSON se passar. Falha nunca
#    sobrescreve o arquivo anterior.
#
# Série HISTÓRICA: não é monitoramento em tempo real nem alerta.
# Uso: python3 scripts/rainfall/fetch_rain.py
# Env: ODIN_DATA_DIR (padrão public/data), RAIN_END_YEAR (padrão 2025),
#      RAIN_REPORT_DIR (padrão rainfall-report)
# ============================================================
from __future__ import annotations

import csv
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
# com alternativas caso a biblioteca renomeie colunas.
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


def log(msg: str) -> None:
    print(f"[rain] {msg}", flush=True)


def pick(columns, role):
    low = {str(c).lower(): c for c in columns}
    for cand in COLS[role]:
        if cand in low:
            return low[cand]
    return None


def frames_from(result) -> list:
    """O retorno do pyuniplu pode ser um DataFrame, uma tupla/lista ou um dict
    de DataFrames. Devolve a lista de DataFrames encontrados."""
    import pandas as pd

    if isinstance(result, pd.DataFrame):
        return [result]
    if isinstance(result, dict):
        result = list(result.values())
    if isinstance(result, (list, tuple)):
        return [r for r in result if isinstance(r, pd.DataFrame)]
    raise TypeError(f"retorno inesperado do pyuniplu: {type(result).__name__}")


def split_frames(frames):
    """Separa a tabela de séries (tem a coluna de chuva) da de metadados."""
    data = info = None
    for f in frames:
        if pick(f.columns, "value") is not None and pick(f.columns, "datetime") is not None:
            data = f if data is None else data
        elif pick(f.columns, "time_step") is not None or pick(f.columns, "lat") is not None:
            info = f if info is None else info
    if data is None:
        raise ValueError(f"nenhuma tabela com colunas de chuva e data; colunas recebidas: {[list(f.columns) for f in frames]}")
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


def station_meta(row: dict) -> dict:
    def num(v):
        try:
            return round(float(v), 5)
        except (TypeError, ValueError):
            return None
    return {
        "code": str(row.get("code")),
        "name": (f"{row.get('name')} ({row.get('state')})" if row.get("name") else None),
        "network": row.get("network"),
        "responsible": row.get("responsible"),
        "lat": num(row.get("lat")),
        "lon": num(row.get("lon")),
        "time_step": row.get("time_step"),
    }


def main() -> int:
    t0 = time.time()
    import pyuniplu  # noqa: F401  (dependência só do job de coleta)

    reader = getattr(pyuniplu, "read_UNIPLU_BR")
    report: dict = {
        "pyuniplu": {
            "version": metadata.version("pyuniplu"),
            "public": sorted(n for n in dir(pyuniplu) if not n.startswith("_")),
            "read_UNIPLU_BR": str(inspect.signature(reader)),
        },
        "years": {},
        "schema": None,
    }
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    records: dict[str, list] = {}
    metas: dict[str, dict] = {}
    all_codes: set[str] = set()
    sub_daily: set[str] = set()
    fixture_written = False

    for year in range(core.REF_START, END_YEAR + 1):
        ty = time.time()
        result = read_year(reader, year)
        frames = frames_from(result)
        data, info = split_frames(frames)
        if report["schema"] is None:
            report["schema"] = {
                "returnType": type(result).__name__,
                "frames": [{"columns": [str(c) for c in f.columns], "dtypes": {str(k): str(v) for k, v in f.dtypes.items()}, "rows": int(len(f))} for f in frames],
            }
            log(f"esquema real: {json.dumps(report['schema'], ensure_ascii=False)}")

        c_code, c_dt, c_val = pick(data.columns, "code"), pick(data.columns, "datetime"), pick(data.columns, "value")
        if c_code is None:
            raise ValueError(f"tabela de séries sem coluna de estação: {list(data.columns)}")

        # Metadados por estação (tabela própria ou colunas na tabela de séries)
        src = info if info is not None else data
        roles = {r: pick(src.columns, r) for r in ("code", "time_step", "network", "responsible", "name", "state", "lat", "lon")}
        if roles["code"] is None:
            raise ValueError(f"metadados sem coluna de estação: {list(src.columns)}")
        meta_df = src[[c for c in roles.values() if c is not None]].drop_duplicates(subset=[roles["code"]])
        for row in meta_df.to_dict("records"):
            norm = {r: row.get(c) for r, c in roles.items() if c is not None}
            code = str(norm["code"])
            metas.setdefault(code, station_meta(norm))

        codes_year = set(data[c_code].astype(str).unique())
        all_codes |= codes_year

        # Resolução temporal: time_step declarado; se não houver, mais de um
        # registro na mesma data indica série sub-diária.
        daily_codes = set()
        for code in codes_year:
            ts = metas.get(code, {}).get("time_step")
            if ts is not None:
                try:
                    if int(float(ts)) == core.DAILY_TIME_STEP_MIN:
                        daily_codes.add(code)
                    else:
                        sub_daily.add(code)
                    continue
                except (TypeError, ValueError):
                    pass
            daily_codes.add(code)
        sub = data[data[c_code].astype(str).isin(daily_codes)]
        if roles["time_step"] is None and len(sub):
            per_day = sub.assign(_d=sub[c_dt].astype(str).str[:10]).groupby([c_code, "_d"]).size()
            multi = {str(c) for (c, _), n in per_day.items() if n > 2}
            sub_daily |= multi
            sub = sub[~sub[c_code].astype(str).isin(multi)]
            daily_codes -= multi

        if not fixture_written and len(data):
            fx = REPORT_DIR / "fixture-uniplu-rj.csv"
            sample = sub.head(400) if len(sub) else data.head(400)
            sample.to_csv(fx, index=False)
            if info is not None:
                info[info[roles["code"]].astype(str).isin(set(sample[c_code].astype(str)))].to_csv(REPORT_DIR / "fixture-uniplu-rj-info.csv", index=False)
            fixture_written = True

        for code, dt, val in zip(sub[c_code].astype(str), sub[c_dt], sub[c_val]):
            records.setdefault(code, []).append((dt, None if val != val else val))
        report["years"][year] = {"rows": int(len(data)), "dailyRows": int(len(sub)), "stations": len(codes_year), "seconds": round(time.time() - ty, 1)}
        log(f"{year}: {len(data)} linhas, {len(sub)} diárias, {len(codes_year)} estações ({report['years'][year]['seconds']} s)")
        del data, sub, frames, result

    # Núcleo: integridade, totais, normal, anomalia
    integrity = core.empty_integrity()
    cleaned = {}
    last_day = None
    for code, recs in records.items():
        days, _ = core.clean_daily(recs, integrity)
        cleaned[code] = days
        valid = [d for d, v in days.items() if v is not None]
        if valid:
            last_day = max(last_day, max(valid)) if last_day else max(valid)
    if last_day is None:
        raise ValueError("nenhum registro diário válido")
    end_y, end_m = last_day.year, last_day.month
    stations = []
    for code, days in cleaned.items():
        meta = dict(metas.get(code, {"code": code}))
        meta.pop("time_step", None)
        st = core.build_station(meta, days, end_y, end_m)
        if st:
            stations.append(st)
    networks = sorted({str(s["network"]) for s in stations if s.get("network")})
    payload = core.build_payload(
        stations,
        generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        end_ym=f"{end_y:04d}-{end_m:02d}",
        evaluated=len(all_codes),
        daily_evaluated=len(records),
        integrity=integrity,
        library={"name": "pyuniplu", "version": report["pyuniplu"]["version"], "url": "https://pypi.org/project/pyuniplu/"},
        networks=networks,
    )

    errors = core.validate(payload)
    text = core.dumps(payload) if not errors else ""
    report["result"] = {
        "stationsEvaluated": len(all_codes),
        "subDailyExcluded": len(sub_daily),
        "dailyStationsEvaluated": len(records),
        "stationsEligible": len(stations),
        "seriesEnd": payload["scope"]["seriesEnd"],
        "integrity": integrity,
        "jsonBytes": len(text.encode("utf-8")),
        "totalSeconds": round(time.time() - t0, 1),
        "gateErrors": errors[:60],
    }
    (REPORT_DIR / "run-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    log(f"resultado: {json.dumps(report['result'], ensure_ascii=False)}")
    if errors:
        log(f"BLOQUEADO — {len(errors)} problema(s); nada foi gravado.")
        for e in errors[:30]:
            log(f"  - {e}")
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(text)
    log(f"PASS — {OUT_FILE} ({len(stations)} estações elegíveis de {len(records)} diárias; {len(all_codes)} avaliadas)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
