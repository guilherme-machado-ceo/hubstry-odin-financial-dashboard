"""ODIN Rainfall (CL-01) — núcleo puro, sem rede e só com a biblioteca padrão.

Série histórica de chuva por estação (UNIPLU-BR), piloto no estado do RJ.
Tudo aqui é determinístico e testado em test_rain.py:

  1. integridade dos registros diários (datas, duplicidades, conflitos,
     sentinelas, negativos e limite físico diário);
  2. total mensal pela WMO-No. 1203, seção 4.4.1(c): só com todos os dias
     do mês observados;
  3. normal mensal 1991–2020 pela WMO-No. 1203, seção 4.4.2: pelo menos 80%
     dos anos (24 de 30), sem critério de anos consecutivos;
  4. anomalia absoluta e relativa (anomPct = null quando a normal é zero);
  5. montagem do JSON e gate (validate).

IMPORTANTE: é série histórica de estações, não monitoramento em tempo real
nem alerta. Completude e gate físico não equivalem a controle de qualidade
meteorológica: o UNIPLU-BR não passou por controle de qualidade.
"""
from __future__ import annotations

import calendar
import json
import math
from datetime import date

SCHEMA_VERSION = 1
UF = "RJ"
REF_START, REF_END = 1991, 2020
REF_YEARS = REF_END - REF_START + 1
MIN_YEARS_FRACTION = 0.8  # WMO-No. 1203, 4.4.2
MIN_YEARS = math.ceil(REF_YEARS * MIN_YEARS_FRACTION)  # 24 de 30
SERIES_START = (REF_START, 1)
DAILY_TIME_STEP_MIN = 1440

# Valores que algumas redes usam para "sem dado". Viram ausência, nunca zero.
SENTINELS = frozenset({-9999.0, -999.9, -999.0, -99.9, -99.0, 9999.0, 99999.0})

# Limites de plausibilidade física, por resolução temporal (CL01-R03).
# São tetos físicos, não controle de qualidade: valores acima deles são
# impossíveis ou praticamente impossíveis; valores abaixo não estão "validados".
PHYSICAL_LIMITS = {
    "dailyMaxMm": 1825.0,
    "monthlyMaxMm": 9300.0,
    "sources": [
        {
            "resolution": "24 h",
            "value": "1825 mm",
            "record": "Foc-Foc, La Réunion, 7–8 jan. 1966",
            "publisher": "WMO — World Weather and Climate Extremes Archive (tabela de recordes, 25 jul. 2025)",
            "url": "https://public.wmo.int/sites/default/files/2025-07/Table_Records_25Jul2025.pdf",
        },
        {
            "resolution": "1 mês",
            "value": "9300 mm",
            "record": "Cherrapunji, Índia, jul. 1861",
            "publisher": "NOAA/NWS HDSC — recordes mundiais de precipitação pontual compilados pela WMO (WMO-No. 168)",
            "url": "https://www.weather.gov/owp/hdsc_world_record",
        },
    ],
}

DATASET = {
    "name": "UNIPLU-BR — Unified Brazilian Rainfall Dataset",
    "doi": "10.5281/zenodo.18883358",
    "url": "https://doi.org/10.5281/zenodo.18883358",
    "license": "CC-BY-4.0",
    "citation": "Lemos, F. C. et al. (2026). UNIPLU-BR. Zenodo. doi:10.5281/zenodo.18883358",
    "qualityControl": "Valores originais das agências (ANA e SGB-CPRM), sem controle de qualidade no dataset.",
}

METHOD = {
    "reference": f"{REF_START}–{REF_END}",
    "monthRule": "WMO-No. 1203, 4.4.1(c): total mensal só com todos os dias do mês observados; nada é estimado.",
    "normalRule": f"WMO-No. 1203, 4.4.2: valor mensal válido em ≥80% dos anos ({MIN_YEARS} de {REF_YEARS}), sem critério de anos consecutivos.",
    "eligibility": "Estação entra só com normal válida nos 12 meses.",
    "aggregation": "Soma de séries diárias (time_step = 1440 min). Redes sub-diárias ficam fora do piloto.",
    "anomaly": "anom = p − normal; anomPct = 100 × anom / normal; anomPct = null quando a normal é zero.",
    "territory": "Estação por estação. Sem média estadual e sem interpolação.",
    "physicalLimits": PHYSICAL_LIMITS,
}

DISCLAIMER_PT = (
    "Série histórica de estações pluviométricas, sem controle de qualidade na origem. "
    "Não é monitoramento em tempo real nem alerta."
)
DISCLAIMER_EN = (
    "Historical rain-gauge series, not quality-controlled at the source. "
    "Not real-time monitoring and not an alert."
)

INTEGRITY_KEYS = (
    "recordsRead", "invalidDates", "duplicatesDropped", "conflictingDays",
    "sentinelsToMissing", "nullsToMissing", "negativesToMissing", "aboveDailyLimit",
)


# ── 1. Integridade ────────────────────────────────────────────────────────────

def empty_integrity() -> dict:
    return {k: 0 for k in INTEGRITY_KEYS}


def _parse_day(raw) -> date | None:
    """Aceita date, datetime, 'AAAA-MM-DD' e 'AAAA-MM-DD hh:mm:ss'. Datas
    impossíveis (ex.: 29/02 fora de ano bissexto) voltam None."""
    if isinstance(raw, date):
        return date(raw.year, raw.month, raw.day)
    s = str(raw).strip()[:10]
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def _clean_value(raw, counts: dict) -> float | None:
    """Converte o valor bruto. None = dia sem observação válida."""
    if raw is None:
        counts["nullsToMissing"] += 1
        return None
    try:
        v = float(raw)
    except (TypeError, ValueError):
        counts["nullsToMissing"] += 1
        return None
    if math.isnan(v) or math.isinf(v):
        counts["nullsToMissing"] += 1
        return None
    if v in SENTINELS:
        counts["sentinelsToMissing"] += 1
        return None
    if v < 0:
        counts["negativesToMissing"] += 1
        return None
    if v > PHYSICAL_LIMITS["dailyMaxMm"]:
        counts["aboveDailyLimit"] += 1
        return None
    return v


def clean_daily(records, counts: dict | None = None) -> tuple[dict, dict]:
    """records: iterável de (data, valor) de UMA estação diária.

    Retorna (days, counts). days[data] = mm (float) ou None (registro presente,
    mas inválido). Dia ausente do dicionário = sem registro. Ausência nunca
    vira zero (CL-R02). Duplicidade idêntica é descartada; registros
    conflitantes na mesma data tornam o dia inválido.
    """
    counts = counts if counts is not None else empty_integrity()
    seen: dict[date, list] = {}
    for raw_day, raw_val in records:
        counts["recordsRead"] += 1
        d = _parse_day(raw_day)
        if d is None:
            counts["invalidDates"] += 1
            continue
        seen.setdefault(d, []).append(raw_val)
    days: dict[date, float | None] = {}
    for d, vals in seen.items():
        cleaned = [_clean_value(v, counts) for v in vals]
        distinct = {c for c in cleaned}
        if len(vals) > 1:
            if len(distinct) == 1:
                counts["duplicatesDropped"] += len(vals) - 1
            else:
                counts["conflictingDays"] += 1
                days[d] = None
                continue
        days[d] = cleaned[0]
    return days, counts


# ── 1b. Resolução temporal (CL01 P1: só estações confirmadas como diárias) ────

def classify_resolution(time_step) -> str:
    """'daily' só com time_step declarado = 1440 min. Valor ausente, vazio ou
    não numérico = 'unknown' (excluída e contada à parte). Qualquer outro
    número = 'subdaily'. Não há inferência a partir das datas."""
    if time_step is None:
        return "unknown"
    try:
        v = float(str(time_step).strip())
    except ValueError:
        return "unknown"
    if math.isnan(v) or math.isinf(v) or v <= 0:
        return "unknown"
    return "daily" if v == DAILY_TIME_STEP_MIN else "subdaily"


def integrity_hotspots(per_station: dict, top: int = 10) -> dict:
    """Distribuição de duplicidades e conflitos por estação (CL01 P2), para
    que uma concentração anormal em poucas estações não passe despercebida."""
    out = {}
    for key in ("duplicatesDropped", "conflictingDays"):
        total = sum(c.get(key, 0) for c in per_station.values())
        ranked = sorted(((code, c.get(key, 0)) for code, c in per_station.items() if c.get(key, 0)),
                        key=lambda x: (-x[1], x[0]))
        top_sum = sum(n for _, n in ranked[:top])
        out[key] = {
            "total": total,
            "stationsAffected": len(ranked),
            "topShare": round(top_sum / total, 3) if total else 0.0,
            "top": [{"code": c, "n": n} for c, n in ranked[:top]],
        }
    return out


# ── 2. Totais mensais ─────────────────────────────────────────────────────────

def month_index(year: int, month: int) -> int:
    return (year - SERIES_START[0]) * 12 + (month - SERIES_START[1])


def ym_of(index: int) -> str:
    y, m = divmod(index + SERIES_START[1] - 1, 12)
    return f"{SERIES_START[0] + y:04d}-{m + 1:02d}"


def monthly_total(days: dict, year: int, month: int) -> float | None:
    """WMO-No. 1203, 4.4.1(c): sem nenhum dia faltante. Fevereiro bissexto
    exige 29 dias."""
    n = calendar.monthrange(year, month)[1]
    total = 0.0
    for day in range(1, n + 1):
        v = days.get(date(year, month, day))
        if v is None:
            return None
        total += v
    return round(total, 1)


def monthly_series(days: dict, end_year: int, end_month: int) -> list:
    """Totais de jan/1991 até o mês final, contíguos; mês inválido = None."""
    out = []
    for i in range(month_index(end_year, end_month) + 1):
        y, m = divmod(i + SERIES_START[1] - 1, 12)
        out.append(monthly_total(days, SERIES_START[0] + y, m + 1))
    return out


# ── 3. Normal climatológica ───────────────────────────────────────────────────

def normals(series: list) -> list[dict]:
    """Normal 1991–2020 de cada mês, com o número de anos válidos usado."""
    out = []
    for m in range(1, 13):
        vals = []
        for y in range(REF_START, REF_END + 1):
            i = month_index(y, m)
            if i < len(series) and series[i] is not None:
                vals.append(series[i])
        mm = round(sum(vals) / len(vals), 1) if len(vals) >= MIN_YEARS else None
        out.append({"m": m, "mm": mm, "yearsValid": len(vals)})
    return out


# ── 4. Anomalia ───────────────────────────────────────────────────────────────

def anomaly(p: float | None, normal: float | None) -> tuple[float | None, float | None]:
    """(anom, anomPct). anomPct = None quando a normal é zero (CL01-R02)."""
    if p is None or normal is None:
        return None, None
    anom = round(p - normal, 1)
    if normal == 0:
        return anom, None
    return anom, round(100.0 * (p - normal) / normal, 1)


# ── 5. Montagem ───────────────────────────────────────────────────────────────

def build_station(meta: dict, days: dict, end_year: int, end_month: int) -> dict | None:
    """Monta a estação; None se não for elegível (normal inválida em algum mês)."""
    series = monthly_series(days, end_year, end_month)
    norm = normals(series)
    if any(n["mm"] is None for n in norm):
        return None
    anom, pct = [], []
    for i, p in enumerate(series):
        month = (i + SERIES_START[1] - 1) % 12
        a, ap = anomaly(p, norm[month]["mm"])
        anom.append(a)
        pct.append(ap)
    return {
        "code": str(meta["code"]),
        "name": meta.get("name") or str(meta["code"]),
        "network": meta.get("network"),
        "responsible": meta.get("responsible"),
        "lat": meta.get("lat"),
        "lon": meta.get("lon"),
        "monthsValid": sum(1 for p in series if p is not None),
        "normal": norm,
        "p": series,
        "anom": anom,
        "anomPct": pct,
    }


def build_payload(stations: list, *, generated_at: str, end_ym: str, evaluated: int,
                  daily_evaluated: int, integrity: dict, library: dict, networks: list,
                  sub_daily_excluded: int = 0, unknown_resolution_excluded: int = 0) -> dict:
    stations = sorted(stations, key=lambda s: (-s["monthsValid"], s["code"]))
    return {
        "schemaVersion": SCHEMA_VERSION,
        "generatedAt": generated_at,
        "dataset": DATASET,
        "library": library,
        "scope": {
            "uf": UF,
            "seriesStart": ym_of(0),
            "seriesEnd": end_ym,
            "networks": networks,
            "stationsEvaluated": evaluated,
            "dailyStationsEvaluated": daily_evaluated,
            "subDailyExcluded": sub_daily_excluded,
            "unknownResolutionExcluded": unknown_resolution_excluded,
            "stationsEligible": len(stations),
        },
        "method": METHOD,
        "integrity": integrity,
        "stations": stations,
        "disclaimer": {"pt": DISCLAIMER_PT, "en": DISCLAIMER_EN},
        "attribution": DATASET["citation"] + " Licença CC BY 4.0. Agregação mensal, normal e anomalia calculadas pela Hubstry (ODIN).",
    }


def dumps(payload: dict) -> str:
    """Serialização estrita: NaN e Infinity levantam ValueError (CL01-R02)."""
    return json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


# ── Gate ──────────────────────────────────────────────────────────────────────

def _finite(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _validate_normals(code, norm: list) -> list[str]:
    if len(norm) != 12:
        return [f"{code}: normal com {len(norm)} meses (esperado 12)"]
    errors = []
    for n in norm:
        if not _finite(n.get("mm")) or n["mm"] < 0:
            errors.append(f"{code}: normal do mês {n.get('m')} inválida ({n.get('mm')})")
        if not isinstance(n.get("yearsValid"), int) or n["yearsValid"] < MIN_YEARS:
            errors.append(f"{code}: normal do mês {n.get('m')} com {n.get('yearsValid')} anos (< {MIN_YEARS})")
    return errors


def _validate_lengths(code, s: dict, n_months: int) -> list[str]:
    return [f"{code}: '{key}' com {len(s.get(key) or [])} meses (esperado {n_months})"
            for key in ("p", "anom", "anomPct") if len(s.get(key) or []) != n_months]


def _validate_month(code, i: int, p, a, ap, normal_mm) -> list[str]:
    where = f"{code} {ym_of(i)}"
    if p is None:
        return [] if a is None and ap is None else [f"{where}: mês inválido com anomalia numérica"]
    if not _finite(p) or p < 0:
        return [f"{where}: precipitação inválida ({p})"]
    errors = []
    if p > PHYSICAL_LIMITS["monthlyMaxMm"]:
        errors.append(f"{where}: {p} mm acima do limite físico mensal")
    exp = anomaly(p, normal_mm)
    if (a, ap) != exp:
        errors.append(f"{where}: anomalia não confere ({a}, {ap}) ≠ {exp}")
    return errors


def _validate_station(s: dict, n_months: int) -> list[str]:
    code = s.get("code")
    norm = s.get("normal") or []
    errors = _validate_normals(code, norm) or _validate_lengths(code, s, n_months)
    if errors:
        return errors
    for i, (p, a, ap) in enumerate(zip(s["p"], s["anom"], s["anomPct"])):
        errors.extend(_validate_month(code, i, p, a, ap, norm[i % 12]["mm"]))
    if sum(1 for p in s["p"] if p is not None) != s.get("monthsValid"):
        errors.append(f"{code}: monthsValid não confere")
    return errors


def validate(payload: dict) -> list[str]:
    """Gate determinístico. Lista vazia = PASS."""
    try:
        dumps(payload)
    except ValueError as err:
        return [f"JSON com NaN/Infinity: {err}"]
    errors = []
    if payload.get("schemaVersion") != SCHEMA_VERSION:
        errors.append(f"schemaVersion {payload.get('schemaVersion')} ≠ {SCHEMA_VERSION}")
    for key in ("generatedAt", "dataset", "library", "scope", "method", "integrity", "stations", "disclaimer", "attribution"):
        if key not in payload:
            errors.append(f"campo ausente: {key}")
    if errors:
        return errors
    scope = payload["scope"]
    if scope.get("seriesStart") != ym_of(0):
        errors.append(f"seriesStart {scope.get('seriesStart')} ≠ {ym_of(0)}")
    try:
        ey, em = (int(x) for x in str(scope.get("seriesEnd")).split("-"))
        n_months = month_index(ey, em) + 1
    except ValueError:
        return errors + [f"seriesEnd inválido: {scope.get('seriesEnd')}"]
    if n_months < month_index(REF_END, 12) + 1:
        errors.append("série termina antes do fim do período de referência")
    stations = payload["stations"]
    if not stations:
        errors.append("nenhuma estação elegível")
    if scope.get("stationsEligible") != len(stations):
        errors.append("stationsEligible não confere com a lista de estações")
    if not (0 < len(stations) <= scope.get("dailyStationsEvaluated", 0) <= scope.get("stationsEvaluated", 0)):
        errors.append("contagens de estações incoerentes (elegíveis ≤ diárias ≤ avaliadas)")
    parts = [scope.get(k) for k in ("dailyStationsEvaluated", "subDailyExcluded", "unknownResolutionExcluded")]
    if all(isinstance(x, int) for x in parts) and sum(parts) != scope.get("stationsEvaluated"):
        errors.append("classificação de resolução não soma o total de estações avaliadas")
    if len({s.get("code") for s in stations}) != len(stations):
        errors.append("códigos de estação duplicados")
    if set(payload["integrity"]) != set(INTEGRITY_KEYS):
        errors.append("integrity com chaves inesperadas")
    for s in stations:
        errors.extend(_validate_station(s, n_months))
    return errors
