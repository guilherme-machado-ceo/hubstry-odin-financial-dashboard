"""ODIN Agro — núcleo puro (sem rede): parse e validação.

Duas fontes públicas, sem chave:
  1. IBGE/SIDRA, tabela 6588 (LSPA — Levantamento Sistemático da Produção
     Agrícola): estimativa mensal da produção da safra do ano, em toneladas.
  2. NASA MODIS MOD13Q1 (via ORNL DAAC): NDVI de 16 dias, 250 m, em pontos
     de regiões agrícolas. Comparamos a composição mais recente com a mesma
     composição do ano anterior (anomalia), o que neutraliza o uso do solo fixo
     de cada ponto.

Tudo aqui é determinístico: nenhum número é estimado ou gerado por IA.
"""
from __future__ import annotations

import math
from statistics import median

SCHEMA_VERSION = 1

# Produtos da tabela 6588 (classificação c48). Códigos conferidos na API SIDRA.
LSPA_PRODUCTS: dict[str, str] = {
    "39443": "Soja",
    "39441": "Milho (1ª safra)",
    "39442": "Milho (2ª safra)",
    "39429": "Algodão herbáceo",
    "39432": "Arroz",
    "39445": "Trigo",
    "39454": "Café arábica",
    "39455": "Café canephora",
    "39456": "Cana-de-açúcar",
}

# Pontos de monitoramento NDVI: municípios do cinturão de grãos.
# A anomalia (ano contra ano, mesma janela) é o que se lê; o nível absoluto
# depende do uso do solo de cada pixel e não deve ser comparado entre pontos.
NDVI_POINTS: list[dict] = [
    {"id": "sorriso-mt", "name": "Sorriso (MT)", "lat": -12.55, "lon": -55.72},
    {"id": "rio-verde-go", "name": "Rio Verde (GO)", "lat": -17.79, "lon": -50.92},
    {"id": "lem-ba", "name": "Luís Eduardo Magalhães (BA)", "lat": -12.09, "lon": -45.80},
    {"id": "dourados-ms", "name": "Dourados (MS)", "lat": -22.22, "lon": -54.81},
    {"id": "cascavel-pr", "name": "Cascavel (PR)", "lat": -24.96, "lon": -53.46},
]

NDVI_FILL = -3000  # valor de preenchimento do MOD13Q1
NDVI_SCALE = 0.0001


def parse_sidra_number(raw: str) -> float | None:
    """SIDRA usa '..', '...', '-' e 'X' para ausência/sigilo."""
    raw = (raw or "").strip()
    if raw in {"", "..", "...", "-", "X"}:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _is_yyyymm(period: str) -> bool:
    return len(period) == 6 and period.isdigit()


def _parse_lspa_row(row: dict) -> tuple[str, dict] | None:
    """Uma linha da API SIDRA vira (código do produto, ponto da série)."""
    code = row.get("D4C", "")
    period = row.get("D3C", "")
    if code not in LSPA_PRODUCTS or not _is_yyyymm(period):
        return None
    point = {"period": f"{period[:4]}-{period[4:]}", "tonnes": parse_sidra_number(row.get("V", ""))}
    return code, point


def _pct_change(latest: dict | None, previous: dict | None) -> float | None:
    if latest is None or previous is None:
        return None
    if not previous["tonnes"]:
        return None
    return round((latest["tonnes"] / previous["tonnes"] - 1) * 100, 2)


def _summarize_product(code: str, points: list[dict]) -> dict:
    points = sorted(points, key=lambda p: p["period"])
    valid = [p for p in points if p["tonnes"] is not None]
    latest = valid[-1] if valid else None
    previous = valid[-2] if len(valid) >= 2 else None
    return {
        "code": code,
        "name": LSPA_PRODUCTS[code],
        "series": points,
        "latestPeriod": latest["period"] if latest else None,
        "latestTonnes": latest["tonnes"] if latest else None,
        "changeVsPreviousEstimatePct": _pct_change(latest, previous),
    }


def parse_lspa(rows: list[dict]) -> list[dict]:
    """Converte a resposta JSON da API SIDRA (primeira linha = cabeçalho)
    em séries por produto, em ordem cronológica.

    Espera colunas D3C (período AAAAMM), D4C (código do produto), V (valor).
    """
    series: dict[str, list[dict]] = {code: [] for code in LSPA_PRODUCTS}
    for row in rows[1:]:
        parsed = _parse_lspa_row(row)
        if parsed:
            series[parsed[0]].append(parsed[1])
    return [_summarize_product(code, series[code]) for code in LSPA_PRODUCTS]


def ndvi_from_pixels(pixels: list[int]) -> float | None:
    """Mediana dos pixels válidos, já escalada (0..1)."""
    valid = [p for p in pixels if p != NDVI_FILL and -2000 <= p <= 10000]
    if not valid:
        return None
    return round(median(valid) * NDVI_SCALE, 4)


def ndvi_anomaly(current: float | None, previous_year: float | None) -> float | None:
    if current is None or previous_year is None:
        return None
    return round(current - previous_year, 4)


def _validate_header(payload: dict) -> list[str]:
    errors = []
    if payload.get("schemaVersion") != SCHEMA_VERSION:
        errors.append("schemaVersion inesperada")
    for key in ("generatedAt", "sources", "lspa", "ndvi"):
        if key not in payload:
            errors.append(f"campo ausente: {key}")
    return errors


def _tonnes_ok(t: float | None) -> bool:
    if t is None:
        return True
    return math.isfinite(t) and 0 < t <= 2e9


def _validate_lspa_product(p: dict) -> list[str]:
    errors = []
    t = p.get("latestTonnes")
    if not _tonnes_ok(t):
        errors.append(f"lspa {p.get('name')}: tonelagem fora da faixa ({t})")
    c = p.get("changeVsPreviousEstimatePct")
    if c is not None and abs(c) > 50:
        errors.append(f"lspa {p.get('name')}: revisão mensal implausível ({c}%)")
    return errors


def _validate_soja(lspa: list[dict]) -> list[str]:
    soja = next((p for p in lspa if p.get("code") == "39443"), None)
    if not soja or soja.get("latestTonnes") is None:
        return ["lspa: soja sem valor"]
    if not (5e7 <= soja["latestTonnes"] <= 3e8):
        return [f"lspa: soja fora da faixa plausível ({soja['latestTonnes']})"]
    return []


def _validate_lspa(lspa: list[dict]) -> list[str]:
    errors = []
    if len(lspa) != len(LSPA_PRODUCTS):
        errors.append(f"lspa: esperados {len(LSPA_PRODUCTS)} produtos, vieram {len(lspa)}")
    with_value = sum(1 for p in lspa if p.get("latestTonnes") is not None)
    if with_value < 5:
        errors.append(f"lspa: só {with_value} produtos com valor (mínimo 5)")
    for p in lspa:
        errors.extend(_validate_lspa_product(p))
    return errors + _validate_soja(lspa)


def _ndvi_in_range(value: float | None) -> bool:
    return value is None or -0.2 <= value <= 1.0


def _is_complete(pt: dict) -> bool:
    return pt.get("current") is not None and pt.get("previousYear") is not None


def _validate_ndvi_point(pt: dict) -> list[str]:
    errors = [
        f"ndvi {pt.get('id')}: {label} fora de [-0.2, 1] ({pt.get(label)})"
        for label in ("current", "previousYear")
        if not _ndvi_in_range(pt.get(label))
    ]
    cur, prev = pt.get("current"), pt.get("previousYear")
    if _is_complete(pt) and pt.get("anomaly") != ndvi_anomaly(cur, prev):
        errors.append(f"ndvi {pt.get('id')}: anomalia não confere com os valores")
    return errors


def _validate_ndvi(ndvi: list[dict]) -> list[str]:
    errors = []
    if len(ndvi) != len(NDVI_POINTS):
        errors.append(f"ndvi: esperados {len(NDVI_POINTS)} pontos, vieram {len(ndvi)}")
    for pt in ndvi:
        errors.extend(_validate_ndvi_point(pt))
    complete = sum(1 for pt in ndvi if _is_complete(pt))
    if complete < 3:
        errors.append(f"ndvi: só {complete} pontos completos (mínimo 3)")
    return errors


def validate(payload: dict) -> list[str]:
    """Gate determinístico. Lista vazia = PASS."""
    errors = _validate_header(payload)
    if errors:
        return errors
    return _validate_lspa(payload["lspa"]) + _validate_ndvi(payload["ndvi"])
