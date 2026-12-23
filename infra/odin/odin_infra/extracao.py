"""Lê os 11 arquivos do ODIN e devolve valores com a natureza declarada.

Naturezas: observacao (valor publicado pela fonte), derivado (cálculo sobre dados da fonte),
estimativa (a própria fonte publica como estimativa) e previsao (saída de modelo).
Só entram arquivos deste catálogo. As constantes de fallback do painel (src/lib/loadClimate.ts
e equivalentes) não fazem parte de nenhum deles e não têm natureza aceita pelo banco.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import datetime, timezone
from itertools import chain
from typing import Any, Iterator, NamedTuple

SEM_EMISSAO = "-infinity"

FONTES = {
    "defillama": ("DefiLlama", "https://defillama.com/", None),
    "owid": ("Our World in Data (Global Carbon Project)", "https://ourworldindata.org/co2-emissions", "CC BY 4.0"),
    "eia-fred": ("EIA via FRED", "https://fred.stlouisfed.org/", None),
    "bcb": ("Banco Central do Brasil (PTAX)", "https://olinda.bcb.gov.br/", None),
    "ibge": ("IBGE, LSPA, tabela 6588", "https://sidra.ibge.gov.br/tabela/6588", None),
    "nasa-modis": ("NASA MODIS MOD13Q1 via ORNL DAAC", "https://modis.ornl.gov/data/modis_webservice.html", None),
    "ecmwf": ("ECMWF AIFS Single", "https://www.ecmwf.int/en/forecasts/datasets/open-data", "CC BY 4.0"),
    "noaa-oisst": ("NOAA OISST v2.1", "https://registry.opendata.aws/noaa-cdr-oceanic/", None),
    "uniplu": ("UNIPLU-BR", "https://doi.org/10.5281/zenodo.18883358", "CC BY 4.0"),
    "ocde-fred": ("OCDE MEI via FRED", "https://fred.stlouisfed.org/", None),
    "cambio": ("Federal Reserve H.10 via FRED; TRM do Banco de la República", "https://fred.stlouisfed.org/", None),
}
CARIMBOS = ("updatedAt", "generatedAt", "retrievedAt")


class Valor(NamedTuple):
    serie: str
    referencia: str
    emitido_em: str
    valor: float
    unidade: str
    natureza: str
    preliminar: bool
    fonte: str


class Medida(NamedTuple):
    unidade: str
    natureza: str
    fonte: str
    emitido_em: str = SEM_EMISSAO
    preliminar: bool = False


class Noticia(NamedTuple):
    titulo: str
    url: str
    veiculo: str | None
    publicado_em: str | None
    tema: str | None


def sha256(dados: bytes) -> str:
    return hashlib.sha256(dados).hexdigest()


def sha256_dados(payload: dict[str, Any]) -> str:
    """Hash do conteúdo sem o carimbo de coleta, em forma canônica."""
    limpo = {k: v for k, v in payload.items() if k not in CARIMBOS}
    return sha256(json.dumps(limpo, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())


def coletado_em(payload: dict[str, Any]) -> str:
    for campo in CARIMBOS:
        if payload.get(campo):
            return instante(payload[campo])
    raise ValueError("arquivo sem carimbo de coleta")


def instante(texto: str) -> str:
    """Aceita data, mês, ano ou data e hora; devolve ISO 8601 em UTC."""
    texto = str(texto)
    completo = {4: texto + "-01-01", 7: texto + "-01"}.get(len(texto), texto)
    valor = datetime.fromisoformat(completo.replace("Z", "+00:00"))
    return (valor if valor.tzinfo else valor.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).isoformat()


def chave(texto: str) -> str:
    ascii_ = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", ascii_).strip("-")


def _v(serie: str, ref: str, valor: Any, medida: Medida) -> Iterator[Valor]:
    if valor is not None:  # ausência na fonte continua ausência: nunca vira zero
        yield Valor(serie, instante(ref), medida.emitido_em, float(valor), medida.unidade, medida.natureza, medida.preliminar, medida.fonte)


def cripto(p):
    for a in p["data"]["assets"]:
        yield from _v(f"cripto.{chave(a['id'])}.preco", p["updatedAt"], a["priceUsd"], Medida("USD", "observacao", "defillama"))


def stablecoins(p):
    for a in p["data"]["assets"]:
        yield from _v(f"stablecoin.{chave(a['symbol'])}.capitalizacao", p["updatedAt"], a["mcapUsd"], Medida("USD", "observacao", "defillama"))
    yield from _v("stablecoin.oito-maiores.capitalizacao", p["updatedAt"], p["data"]["totalMcapUsd"], Medida("USD", "derivado", "defillama"))


def rwa(p):
    for grupo, nome in (("rwa", "rwa"), ("tokenizedCarbon", "carbono-tokenizado")):
        for a in p["data"].get(grupo, []):
            yield from _v(f"{nome}.{chave(a['name'])}.tvl", p["updatedAt"], a.get("tvlUsd"), Medida("USD", "observacao", "defillama"))


def co2(p):
    for s in p["data"]["series"]:
        for ano, valor in s["points"]:
            yield from _v(f"co2-consumo.{chave(s['code'])}.per-capita", str(ano), valor, Medida("tCO2/hab", "estimativa", "owid"))


def cotacoes(p):
    for nome, q in p["data"].items():
        unidade, fonte = ("BRL/USD", "bcb") if nome == "ptax" else ("USD/bbl", "eia-fred")
        yield from _v(f"cotacao.{nome}", q["date"], q["value"], Medida(unidade, "observacao", fonte))


def _safra(c):
    for m in c["series"]:
        yield from _v(f"safra.{chave(c['name'])}.producao", m["period"], m["tonnes"], Medida("t", "estimativa", "ibge"))


def _ndvi(n):
    serie = f"ndvi.{chave(n['id'])}"
    yield from _v(serie, n["compositeDate"], n["current"], Medida("indice", "derivado", "nasa-modis"))
    yield from _v(serie, n["previousYearDate"], n["previousYear"], Medida("indice", "derivado", "nasa-modis"))


def agro(p):
    return chain(chain.from_iterable(map(_safra, p["lspa"])), chain.from_iterable(map(_ndvi, p["ndvi"])))


CAMPOS_AIFS = (("t2mC", "temperatura", "°C"), ("wind10mMs", "vento", "m/s"), ("mslHPa", "pressao", "hPa"))


def _previsao(cidade, emitido):
    for passo in cidade["forecast"]:
        for campo, nome, unidade in CAMPOS_AIFS:
            yield from _v(f"previsao.{chave(cidade['city'])}.{nome}", passo["time"], passo.get(campo), Medida(unidade, "previsao", "ecmwf", emitido_em=emitido))


def aifs(p):
    emitido = instante(p["initTime"])
    for cidade in p["data"]["cities"]:
        yield from _previsao(cidade, emitido)


def enso(p):
    for d in p["series"]:
        yield from _v("oceano.nino34.anomalia", d["date"], d["anomC"], Medida("°C", "derivado", "noaa-oisst", preliminar=bool(d["preliminary"])))


def chuva(p):
    ano, mes = map(int, p["scope"]["seriesStart"].split("-"))
    for e in p["stations"]:
        for i, mm in enumerate(e["p"]):
            a, m = divmod(mes - 1 + i, 12)
            yield from _v(f"chuva.{chave(e['code'])}.total-mensal", f"{ano + a}-{m + 1:02d}", mm, Medida("mm", "derivado", "uniplu"))


def _anual(serie, anos, unidade, fonte):
    for ano, valor in anos.items():
        yield from _v(serie, ano, valor, Medida(unidade, "derivado", fonte))


def _juros(c):
    serie = f"juros10a.{chave(c['flag'])}.diferencial-eua"
    yield from _v(serie, c["latest"]["month"], c["latest"]["bps"], Medida("pb", "derivado", "ocde-fred"))
    yield from _anual(serie + ".media-anual", c["annual"], "pb", "ocde-fred")


def _cambio(c):
    serie, corrente = f"cambio.{chave(c['code'])}.volatilidade", c.get("ytd")
    yield from _anual(serie + ".anual", c["annual"], "%", "cambio")
    if corrente:
        yield from _v(serie + ".ano-corrente", corrente["to"], corrente["vol"], Medida("%", "derivado", "cambio"))


def _petroleo(nome, o):
    if o:
        yield from _anual(f"cotacao.{nome}.media-anual", o["annual"], "USD/bbl", "eia-fred")
        yield from _v(f"cotacao.{nome}", o["latest"]["date"], o["latest"]["value"], Medida("USD/bbl", "observacao", "eia-fred"))


def mercados(p):
    return chain(
        chain.from_iterable(map(_juros, p["yieldDifferential"]["countries"])),
        chain.from_iterable(map(_cambio, p["fxVolatility"]["currencies"])),
        _petroleo("brent", p["oil"].get("brent")), _petroleo("wti", p["oil"].get("wti")))


def noticias(p) -> Iterator[Noticia]:
    for i in p["data"]["items"]:
        yield Noticia(i["title"], i["url"], i.get("source"), i.get("publishedAt"), i.get("feed"))


def nenhum(_p):
    return iter(())


# arquivo no repositório -> (extrator de valores, extrator de notícias)
CATALOGO = {
    "public/data/crypto-market.json": (cripto, nenhum),
    "public/data/stablecoins.json": (stablecoins, nenhum),
    "public/data/rwa-protocols.json": (rwa, nenhum),
    "public/data/owid-co2.json": (co2, nenhum),
    "public/data/quotes.json": (cotacoes, nenhum),
    "public/data/news.json": (nenhum, noticias),
    "public/data/agro.json": (agro, nenhum),
    "public/data/aifs-forecast.json": (aifs, nenhum),
    "public/data/enso-oisst.json": (enso, nenhum),
    "public/data/rainfall-rj.json": (chuva, nenhum),
    "src/data/generated/open-markets.json": (mercados, nenhum),
}
