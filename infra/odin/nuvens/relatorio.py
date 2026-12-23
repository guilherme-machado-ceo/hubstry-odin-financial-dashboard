"""Decide o próximo passo e escreve os relatórios do ODIN-INFRA-02. Só usa a biblioteca padrão.

  relatorio.py abrir                      abre a issue de acompanhamento, com o prazo
  relatorio.py decidir                    escreve acao=... em GITHUB_OUTPUT
  relatorio.py publicar <tipo> <pasta>    comenta na issue e grava o texto na pasta

A issue é o registro público e também a memória: marcas <!-- odin:... --> do próprio robô dizem o que já foi feito.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from typing import NamedTuple

REPO = os.environ.get("GITHUB_REPOSITORY", "guilherme-machado-ceo/hubstry-odin-financial-dashboard")
ROBO = "github-actions[bot]"
UTC = timezone.utc
NUVENS = {"gke": "Google", "eks": "AWS"}
# Coletor -> workflow de produção equivalente no GitHub Actions
PRODUCAO = {"diario": "main.yml", "mercados": "open-markets.yml", "agro": "agro.yml",
            "previsao": "aifs-forecast.yml", "oceano": "enso-oisst.yml", "chuva": "rainfall.yml"}
CRON_PRODUCAO = {"diario": "17 6 * * *", "mercados": "41 6 * * 1", "agro": "47 10 * * 1",
                 "previsao": "23 8,20 * * *", "oceano": "17 9 * * *", "chuva": "53 11 1 1,4,7,10 *"}
# US$ por hora, preços de tabela consultados em 23/12/2026. Máquinas: us-central1 e us-east-1.
MES = 730
PRECO = {"gke": {"cluster": 0.10, "máquina e2-standard-2": 0.067, "IP público": 0.005, "discos (40 GB)": 40 * 0.10 / MES},
         "eks": {"cluster": 0.10, "máquina t3.large": 0.0832, "IP público": 0.005, "discos (40 GB)": 40 * 0.08 / MES}}
TETO = 70.0
ENCERRAR_EM = 64.0           # estimativa sem créditos que antecipa o fim
FOLGA = timedelta(hours=12)  # o encerramento com relatório vem antes do desligamento automático


def quando(texto: str) -> datetime:
    return datetime.fromisoformat(texto.replace("Z", "+00:00")).astimezone(UTC)


# --- horários -------------------------------------------------------------------------------------
def _campo(regra: str, valor: int) -> bool:
    for parte in regra.split(","):
        base, _, passo = parte.partition("/")
        if base == "*" and valor % int(passo or 1) == 0 or base.isdigit() and int(base) == valor:
            return True
    return False


def dispara(cron: str, t: datetime) -> bool:
    m, h, dia, mes, semana = cron.split()
    return all(_campo(r, v) for r, v in ((m, t.minute), (h, t.hour), (dia, t.day), (mes, t.month), (semana, t.isoweekday() % 7)))


def previstos(cron: str, inicio: datetime, fim: datetime) -> list[datetime]:
    t = inicio.replace(second=0, microsecond=0) + timedelta(minutes=1)
    achados = []
    while t <= fim:
        if dispara(cron, t):
            achados.append(t)
        t += timedelta(minutes=1)
    return achados


# --- decisão --------------------------------------------------------------------------------------
class Estado(NamedTuple):
    inicio: datetime
    prazo: datetime
    marcas: dict[str, datetime]


def custo(estado: Estado, agora: datetime) -> dict[str, dict[str, float]]:
    """Estimativa pelo tempo ligado, a preço de tabela e sem créditos."""
    fim = min(agora, estado.marcas.get("encerrado", agora))
    horas = max((fim - estado.inicio).total_seconds() / 3600, 0)
    pausa = 0.0
    if "pausado" in estado.marcas:
        pausa = max((min(fim, estado.marcas.get("religado", fim)) - estado.marcas["pausado"]).total_seconds() / 3600, 0)
    total = {}
    for nuvem, itens in PRECO.items():
        parada = pausa if nuvem == "gke" else 0
        total[nuvem] = {i: p * (horas - (parada if i.startswith(("máquina", "IP")) else 0)) for i, p in itens.items()}
    return total


def soma(custos: dict[str, dict[str, float]]) -> float:
    return sum(sum(c.values()) for c in custos.values())


def decidir(estado: Estado, agora: datetime) -> str:
    marcas, idade = estado.marcas, agora - estado.inicio
    if "encerrado" in marcas:  # a fatura da AWS leva um dia para fechar
        return "conferir" if agora - marcas["encerrado"] >= timedelta(hours=36) else "nada"
    if agora >= estado.prazo - FOLGA or soma(custo(estado, agora)) >= ENCERRAR_EM:
        return "encerrar"
    if "implantado" not in marcas:
        return "nada"
    if "pausado" in marcas and "religado" not in marcas:
        if agora - marcas["pausado"] >= timedelta(hours=20):
            return "religar"
    elif idade >= timedelta(days=3) and "pausado" not in marcas:
        return "pausar"
    return "nada" if f"diario:{agora.date()}" in marcas else "diario"


# --- GitHub ---------------------------------------------------------------------------------------
def gh(caminho: str, metodo: str = "GET", **corpo) -> object:
    comando = ["gh", "api", "-X", metodo, caminho] + (["--input", "-"] if corpo else [])
    r = subprocess.run(comando, input=json.dumps(corpo) if corpo else None, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"gh api {caminho}: {r.stderr.strip()}")
    return json.loads(r.stdout or "null")


def _marcas(textos: list[tuple[str, str]]) -> dict[str, datetime]:
    marcas = {}
    for texto, data in textos:
        for pedaco in texto.split("<!-- odin:")[1:]:
            marcas[pedaco.split(" -->")[0]] = quando(data)
    return marcas


def issue_aberta() -> tuple[int, Estado] | None:
    """Só valem a issue e os comentários escritos pelo robô deste repositório: a issue é pública."""
    for i in gh(f"repos/{REPO}/issues?state=open&labels=odin-nuvens&per_page=50"):
        if i["user"]["login"] != ROBO or "pull_request" in i:
            continue
        textos = [(i["body"], i["created_at"])]
        for pagina in range(1, 11):
            lote = gh(f"repos/{REPO}/issues/{i['number']}/comments?per_page=100&page={pagina}")
            textos += [(c["body"], c["created_at"]) for c in lote if c["user"]["login"] == ROBO]
            if len(lote) < 100:
                break
        marcas = _marcas(textos)
        prazo = next(m for m in marcas if m.startswith("prazo:"))[6:]
        inicio = next(m for m in marcas if m.startswith("inicio:"))[7:]
        return i["number"], Estado(quando(inicio), quando(prazo), marcas)
    return None


def execucoes_producao(coletor: str, inicio: datetime) -> list[dict]:
    r = gh(f"repos/{REPO}/actions/workflows/{PRODUCAO[coletor]}/runs?event=schedule&per_page=100&created=%3E%3D{inicio:%Y-%m-%dT%H:%M:%SZ}")
    return r["workflow_runs"]


# --- medidas --------------------------------------------------------------------------------------
class Pontualidade(NamedTuple):
    previstas: int
    feitas: int
    boas: int
    parciais: int
    falhas: int
    atrasos: list[float]  # minutos


def _json(pasta: Path, nuvem: str, nome: str):
    arquivo = pasta / nuvem / f"{nome}.json"
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else None


class Periodo(NamedTuple):
    inicio: datetime
    fim: datetime
    pausa: tuple[datetime, datetime] | None = None  # intervalo em que a nuvem ficou desligada de propósito

    def vale(self, t: datetime) -> bool:
        return self.inicio < t <= self.fim and not (self.pausa and self.pausa[0] <= t <= self.pausa[1])

    def previstas(self, cron: str) -> int:
        return sum(map(self.vale, previstos(cron, self.inicio, self.fim)))


def pontualidade_nuvem(pasta: Path, nuvem: str, periodo: Periodo) -> dict[str, Pontualidade]:
    execucoes, horarios = _json(pasta, nuvem, "execucoes"), _json(pasta, nuvem, "horarios")
    if execucoes is None or horarios is None:
        return {}
    crons = {h["metadata"]["name"]: h["spec"]["schedule"] for h in horarios["items"]}
    saida = {}
    for coletor in PRODUCAO:
        grupos: dict[str, list[dict]] = {}
        for e in execucoes:
            if e["coletor"] == coletor and e["agendado_para"] and periodo.vale(quando(e["agendado_para"])):
                grupos.setdefault(e["agendado_para"], []).append(e)
        ultimos = [g[-1]["status"] for g in grupos.values()]  # vale a última tentativa de cada horário
        saida[coletor] = Pontualidade(
            periodo.previstas(crons[coletor]), len(grupos),
            sum(s in ("sucesso", "inalterado") for s in ultimos), ultimos.count("falha_parcial"), ultimos.count("falha"),
            [(quando(g[0]["inicio"]) - quando(a)).total_seconds() / 60 for a, g in grupos.items()])
    return saida


def pontualidade_producao(periodo: Periodo) -> dict[str, Pontualidade]:
    saida = {}
    for coletor, cron in CRON_PRODUCAO.items():
        runs = execucoes_producao(coletor, periodo.inicio)
        atrasos = []
        for r in runs:  # atraso em relação ao último horário previsto antes do início
            criado = quando(r["created_at"])
            if antes := previstos(cron, criado - timedelta(days=8), criado):
                atrasos.append((criado - antes[-1]).total_seconds() / 60)
        fins = [r["conclusion"] for r in runs]
        saida[coletor] = Pontualidade(periodo.previstas(cron), len(runs), fins.count("success"), 0, sum(f not in ("success", None) for f in fins), atrasos)
    return saida


def fatura_aws(inicio: datetime, agora: datetime) -> list[str]:
    def consultar(filtro: dict) -> dict[str, float]:
        r = subprocess.run(["aws", "ce", "get-cost-and-usage", "--time-period", f"Start={inicio.date()},End={agora.date() + timedelta(days=1)}",
                            "--granularity", "DAILY", "--metrics", "UnblendedCost", "--group-by", "Type=DIMENSION,Key=SERVICE",
                            "--filter", json.dumps(filtro), "--output", "json"], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(r.stderr.strip()[:200])
        total: dict[str, float] = {}
        for dia in json.loads(r.stdout)["ResultsByTime"]:
            for g in dia["Groups"]:
                total[g["Keys"][0]] = total.get(g["Keys"][0], 0) + float(g["Metrics"]["UnblendedCost"]["Amount"])
        return total
    credito = {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Credit"]}}
    try:
        uso, creditos = consultar({"Not": credito}), consultar(credito)
    except RuntimeError as e:
        return [f"Fatura da AWS indisponível agora: {e}"]
    linhas = [f"| {s} | {v:.2f} | {creditos.get(s, 0):.2f} |" for s, v in sorted(uso.items(), key=lambda x: -x[1]) if v >= 0.01]
    return ["Fatura da AWS no período, **conta inteira** (inclui o que já existia fora deste teste; os dados chegam com até um dia de atraso):", "",
            "| Serviço | Uso (US$) | Créditos (US$) |", "|---|---:|---:|", *linhas,
            f"| **Total** | **{sum(uso.values()):.2f}** | **{sum(creditos.values()):.2f}** |"]


# --- texto ----------------------------------------------------------------------------------------
def _minutos(atrasos: list[float]) -> str:
    if not atrasos:
        return "–"
    def f(m: float) -> str:
        return f"{m:.0f} min" if m < 120 else f"{m / 60:.1f} h"
    return f"{f(median(atrasos))} / {f(max(atrasos))}"


def tabela_pontualidade(pasta: Path, estado: Estado, agora: datetime) -> list[str]:
    m = estado.marcas
    periodo = Periodo(m.get("implantado", estado.inicio), min(agora, m.get("encerrado", agora)))
    pausa = (m["pausado"], m.get("religado", agora)) if "pausado" in m else None
    linhas = ["| Coletor | Onde | Previstas | Feitas | Boas | Parciais | Falhas | Atraso mediano / maior |", "|---|---|---:|---:|---:|---:|---:|---:|"]
    fontes = {nome: pontualidade_nuvem(pasta, n, periodo._replace(pausa=pausa if n == "gke" else None)) for n, nome in NUVENS.items()}
    fontes["GitHub (produção)"] = pontualidade_producao(periodo)
    for coletor in PRODUCAO:
        for onde, dados in fontes.items():
            if p := dados.get(coletor):
                linhas.append(f"| {coletor} | {onde} | {p.previstas} | {p.feitas} | {p.boas} | {p.parciais} | {p.falhas} | {_minutos(p.atrasos)} |")
    return linhas


def tabela_falhas(pasta: Path) -> list[str]:
    contagem: dict[tuple[str, str, str], list[int]] = {}
    for posicao, nuvem in enumerate(NUVENS):
        for f in _json(pasta, nuvem, "falhas") or []:
            contagem.setdefault((f["coletor"], f["item"], f["detalhe"] or f["status"]), [0, 0])[posicao] += 1
    if not contagem:
        return ["Nenhuma falha de fonte registrada."]
    celula = lambda t: t.replace("|", "/").replace("\n", " ").replace("<", "&lt;").replace("@", "(at)")[:110]  # noqa: E731
    linhas = [f"| {c} | {celula(i)} | {celula(d)} | {g} | {a} |" for (c, i, d), (g, a) in sorted(contagem.items(), key=lambda x: -sum(x[1]))]
    return ["| Coletor | Fonte ou série | Motivo | Google | AWS |", "|---|---|---|---:|---:|", *linhas[:25]]


def tabela_arquivos(pasta: Path) -> list[str]:
    lados = {n: {a["arquivo"]: a for a in _json(pasta, n, "arquivos") or []} for n in NUVENS}
    linhas = ["| Arquivo | Versões Google | Versões AWS | Última Google | Última AWS | Mesmo dado agora |", "|---|---:|---:|---|---|---|"]
    vazio = {"versoes": "–", "coletado_em": "–", "sha256_dados": None}
    for nome in sorted(set(lados["gke"]) | set(lados["eks"])):
        g, a = lados["gke"].get(nome, vazio), lados["eks"].get(nome, vazio)
        igual = "–" if None in (g["sha256_dados"], a["sha256_dados"]) else "sim" if g["sha256_dados"] == a["sha256_dados"] else "não"
        linhas.append(f"| `{nome}` | {g['versoes']} | {a['versoes']} | {g['coletado_em'][:16]} | {a['coletado_em'][:16]} | {igual} |")
    return linhas


def continuidade(pasta: Path, estado: Estado) -> list[str]:
    if "pausado" not in estado.marcas:
        return ["O Google ainda não foi desligado."]
    de, ate = estado.marcas["pausado"], estado.marcas.get("religado", datetime.now(UTC))
    dentro = [e for e in _json(pasta, "eks", "execucoes") or [] if de <= quando(e["inicio"]) <= ate]
    uteis = [e for e in dentro if e["status"] in ("sucesso", "inalterado", "falha_parcial")]
    return [f"Google desligado por {(ate - de).total_seconds() / 3600:.1f} h, a partir de {de:%d/%m %H:%M} UTC. "
            f"Nesse intervalo a AWS iniciou {len(dentro)} coletas; {len(uteis)} gravaram dados.",
            "Isso mostra que uma nuvem continua coletando sem a outra. Não é alta disponibilidade: os dois bancos são independentes e não se sincronizam."]


def tabela_custo(estado: Estado, agora: datetime) -> list[str]:
    custos = custo(estado, agora)
    linhas = ["| Nuvem | Item | US$ |", "|---|---|---:|"]
    linhas += [f"| {NUVENS[n]} | {i} | {v:.2f} |" for n, itens in custos.items() for i, v in itens.items()]
    return [*linhas, f"| **Total estimado** | sem créditos, sem tráfego | **{soma(custos):.2f}** |", "",
            f"Teto autorizado: US$ {TETO:.0f}. A tarifa do cluster no Google (US$ {custos['gke']['cluster']:.2f}) costuma ser coberta pelo crédito mensal de US$ 74,40 "
            "por conta de faturamento. A fatura do Google não é lida daqui; o valor exato aparece no console de faturamento."]


def _trecho(pasta: Path, nome: str, senao: str) -> list[str]:
    arquivo = pasta / nome
    return ["```", arquivo.read_text(encoding="utf-8").strip(), "```"] if arquivo.exists() else [senao]


def montar(tipo: str, pasta: Path, estado: Estado, agora: datetime) -> str:
    titulo = {"implantado": "Implantação concluída", "diario": "Relatório do dia", "pausado": "Google desligado para o teste de continuidade",
              "religado": "Google religado", "encerrado": "Relatório final", "conferido": "Conferência após o encerramento"}[tipo]
    partes = [f"## {titulo}: {agora:%d/%m/%Y %H:%M} UTC", os.environ.get("ODIN_AVISO", "")]
    if tipo in ("implantado", "encerrado"):
        partes += ["### Mesmas imagens nas duas nuvens", *_trecho(pasta, "digests.txt", "Os códigos das imagens estão no comentário de implantação.")]
        partes += ["### Cópias cruzadas", *_trecho(pasta, "copias-cruzadas.txt", "**Não concluídas nesta execução.**")]
    if tipo == "implantado":
        iguais = {n: (pasta / n / "historico-conferido.json") for n in NUVENS}
        for n, arquivo in iguais.items():
            partes += [f"### Histórico no {NUVENS[n]}", *_trecho(pasta, f"{n}/{arquivo.name}", "**Não conferido.**")]
    if tipo not in ("pausado", "conferido"):
        partes += ["### Coletas", *tabela_pontualidade(pasta, estado, agora), "", "### Falhas de fonte", *tabela_falhas(pasta), "", "### Dados", *tabela_arquivos(pasta)]
    if tipo != "implantado":
        partes += ["", "### Continuidade", *continuidade(pasta, estado)] if tipo != "conferido" else []
    if tipo in ("encerrado", "conferido"):
        partes += ["", "### Limpeza", *_trecho(pasta, "limpeza.txt", "**Limpeza não confirmada. O desligamento automático segue ativo; veja o log.**")]
    partes += ["", "### Custo", *tabela_custo(estado, agora)]
    if tipo in ("diario", "encerrado", "conferido"):
        partes += ["", *fatura_aws(estado.inicio, agora)]
    return "\n".join(p for i, p in enumerate(partes) if p or i > 1)


# --- comandos -------------------------------------------------------------------------------------
def abrir() -> None:
    if issue_aberta():
        return
    prazo = quando(os.environ["ODIN_PRAZO"] + "+00:00")
    inicio = prazo - timedelta(days=7)
    try:
        gh(f"repos/{REPO}/labels", "POST", name="odin-nuvens", color="0e8a16")
    except RuntimeError:
        pass  # o rótulo já existe
    gh(f"repos/{REPO}/issues", "POST", title=f"ODIN-INFRA-02: GKE e EKS até {prazo:%d/%m/%Y}", labels=["odin-nuvens"], body=(
        f"Acompanhamento automático do teste de sete dias em duas nuvens.\n\nInício da cobrança: {inicio:%d/%m/%Y %H:%M} UTC. "
        f"Desligamento automático: {prazo:%d/%m/%Y %H:%M} UTC. Teto: US$ {TETO:.0f}.\n\nA produção atual não é alterada.\n\n"
        f"<!-- odin:inicio:{inicio:%Y-%m-%dT%H:%M:%SZ} --><!-- odin:prazo:{prazo:%Y-%m-%dT%H:%M:%SZ} -->"))


def comando_decidir() -> None:
    achada, pedida = issue_aberta(), os.environ.get("ODIN_ACAO") or "automatica"
    acao = pedida
    if pedida == "automatica":
        acao = decidir(achada[1], datetime.now(UTC)) if achada else "nada"
    elif pedida != "implantar" and not achada:
        raise SystemExit("Não há teste em andamento.")
    marcas = achada[1].marcas if achada else {}
    google = "pausado" not in marcas or "religado" in marcas
    retrato = next((m[8:] for m in marcas if m.startswith("retrato:")), "")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
        f.write(f"acao={acao}\ngoogle_ligado={str(google).lower()}\nretrato={retrato}\n")
    print("Ação:", acao)


def publicar(tipo: str, pasta: Path) -> None:
    numero, estado = issue_aberta()
    texto = montar(tipo, pasta, estado, datetime.now(UTC))
    (pasta / f"relatorio-{tipo}.md").write_text(texto, encoding="utf-8")
    marcas = [f"diario:{date.today()}"] if tipo == "diario" else [] if os.environ.get("ODIN_AVISO") else [tipo]
    retrato = pasta / "retrato-pausa.sha256"
    if tipo == "pausado":
        marcas.append(f"retrato:{retrato.read_text().strip()}")
    rodape = f"\n\n[Execução completa](https://github.com/{REPO}/actions/runs/{os.environ.get('GITHUB_RUN_ID', '')})\n" + "".join(f"<!-- odin:{m} -->" for m in marcas)
    gh(f"repos/{REPO}/issues/{numero}/comments", "POST", body=texto[:60000] + rodape)
    if tipo == "conferido" and (pasta / "limpeza.txt").exists():
        gh(f"repos/{REPO}/issues/{numero}", "PATCH", state="closed")


if __name__ == "__main__":
    comando, *resto = sys.argv[1:]
    {"abrir": abrir, "decidir": comando_decidir, "publicar": lambda t, p: publicar(t, Path(p))}[comando](*resto)
