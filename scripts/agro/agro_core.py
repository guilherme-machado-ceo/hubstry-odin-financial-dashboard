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


def parse_lspa(rows: list[dict]) -> list[dict]:
    """Converte a resposta JSON da API SIDRA (primeira linha = cabeçalho)
    em séries por produto, em ordem cronológica.

    Espera colunas D3C (período AAAAMM), D4C (código do produto), V (valor).
    """
    series: dict[str, list[dict]] = {code: [] for code in LSPA_PRODUCTS}
    for row in rows[1:]:
        code = row.get("D4C", "")
        if code not in series:
            continue
        period = row.get("D3C", "")
        if len(period) != 6 or not period.isdigit():
            continue
        value = parse_sidra_number(row.get("V", ""))
        series[code].append({"period": f"{period[:4]}-{period[4:]}", "tonnes": value})
    out = []
    for code, name in LSPA_PRODUCTS.items():
        points = sorted(series[code], key=lambda p: p["period"])
        valid = [p for p in points if p["tonnes"] is not None]
        latest = valid[-1] if valid else None
        previous = valid[-2] if len(valid) >= 2 else None
        change = None
        if latest and previous and previous["tonnes"]:
            change = round((latest["tonnes"] / previous["tonnes"] - 1) * 100, 2)
        out.append(
            {
                "code": code,
                "name": name,
                "series": points,
                "latestPeriod": latest["period"] if latest else None,
                "latestTonnes": latest["tonnes"] if latest else None,
                "changeVsPreviousEstimatePct": change,
            }
        )
    return out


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


def validate(payload: dict) -> list[str]:
    """Gate determinístico. Lista vazia = PASS."""
    errors: list[str] = []
    if payload.get("schemaVersion") != SCHEMA_VERSION:
        errors.append("schemaVersion inesperada")
    for key in ("generatedAt", "sources", "lspa", "ndvi"):
        if key not in payload:
            errors.append(f"campo ausente: {key}")
    if errors:
        return errors

    lspa = payload["lspa"]
    if len(lspa) != len(LSPA_PRODUCTS):
        errors.append(f"lspa: esperados {len(LSPA_PRODUCTS)} produtos, vieram {len(lspa)}")
    with_value = [p for p in lspa if p.get("latestTonnes") is not None]
    if len(with_value) < 5:
        errors.append(f"lspa: só {len(with_value)} produtos com valor (mínimo 5)")
    for p in lspa:
        t = p.get("latestTonnes")
        if t is not None and (not math.isfinite(t) or t <= 0 or t > 2e9):
            errors.append(f"lspa {p.get('name')}: tonelagem fora da faixa ({t})")
        c = p.get("changeVsPreviousEstimatePct")
        if c is not None and abs(c) > 50:
            errors.append(f"lspa {p.get('name')}: revisão mensal implausível ({c}%)")
    soja = next((p for p in lspa if p.get("code") == "39443"), None)
    if not soja or soja.get("latestTonnes") is None:
        errors.append("lspa: soja sem valor")
    elif not (5e7 <= soja["latestTonnes"] <= 3e8):
        errors.append(f"lspa: soja fora da faixa plausível ({soja['latestTonnes']})")

    ndvi = payload["ndvi"]
    if len(ndvi) != len(NDVI_POINTS):
        errors.append(f"ndvi: esperados {len(NDVI_POINTS)} pontos, vieram {len(ndvi)}")
    ok_points = 0
    for pt in ndvi:
        cur = pt.get("current")
        prev = pt.get("previousYear")
        for label, v in (("current", cur), ("previousYear", prev)):
            if v is not None and not (-0.2 <= v <= 1.0):
                errors.append(f"ndvi {pt.get('id')}: {label} fora de [-0.2, 1] ({v})")
        if cur is not None and prev is not None:
            ok_points += 1
            if pt.get("anomaly") != ndvi_anomaly(cur, prev):
                errors.append(f"ndvi {pt.get('id')}: anomalia não confere com os valores")
    if ok_points < 3:
        errors.append(f"ndvi: só {ok_points} pontos completos (mínimo 3)")
    return errors
