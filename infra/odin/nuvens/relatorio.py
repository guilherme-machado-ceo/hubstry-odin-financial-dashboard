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
from datetime import datetime, timedelta, timezone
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
def _parte(regra: str, valor: int) -> bool:
    base, _, passo = regra.partition("/")
    return valor % int(passo or 1) == 0 if base == "*" else int(base) == valor


def _campo(regra: str, valor: int) -> bool:
    return any(_parte(parte, valor) for parte in regra.split(","))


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


def horas_de_pausa(marcas: dict[str, datetime], fim: datetime) -> float:
    if "pausado" not in marcas:
        return 0.0
    return max((min(fim, marcas.get("religado", fim)) - marcas["pausado"]).total_seconds() / 3600, 0)


def custo(estado: Estado, agora: datetime) -> dict[str, dict[str, float]]:
    """Estimativa pelo tempo ligado, a preço de tabela e sem créditos."""
    fim = min(agora, estado.marcas.get("encerrado", agora))
    ligado = max((fim - estado.inicio).total_seconds() / 3600, 0)
    maquina_google = ligado - horas_de_pausa(estado.marcas, fim)
    horas = {("gke", "máquina e2-standard-2"): maquina_google, ("gke", "IP público"): maquina_google}
    return {n: {i: p * horas.get((n, i), ligado) for i, p in itens.items()} for n, itens in PRECO.items()}


def soma(custos: dict[str, dict[str, float]]) -> float:
    return sum(sum(c.values()) for c in custos.values())


def _passo_da_pausa(estado: Estado, agora: datetime) -> str | None:
    marcas = estado.marcas
    if "religado" in marcas:
        return None
    if "pausado" in marcas:
        return "religar" if agora - marcas["pausado"] >= timedelta(hours=20) else None
    return "pausar" if agora - estado.inicio >= timedelta(days=3) else None


def decidir(estado: Estado, agora: datetime) -> str:
    marcas = estado.marcas
    if "encerrado" in marcas:  # a fatura da AWS leva um dia para fechar
        return "conferir" if agora - marcas["encerrado"] >= timedelta(hours=36) else "nada"
    if agora >= estado.prazo - FOLGA or soma(custo(estado, agora)) >= ENCERRAR_EM:
        return "encerrar"
    if "implantado" not in marcas:
        return "nada"
    return _passo_da_pausa(estado, agora) or ("nada" if f"diario:{agora.date()}" in marcas else "diario")


# --- GitHub ---------------------------------------------------------------------------------------
def gh(caminho: str, metodo: str = "GET", **corpo) -> object:
    comando = ["gh", "api", "-X", metodo, caminho] + (["--input", "-"] if corpo else [])
    r = subprocess.run(comando, input=json.dumps(corpo) if corpo else None, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"gh api {caminho}: {r.stderr.strip()}")
    return json.loads(r.stdout or "null")


def _marcas(escritos: list[dict]) -> dict[str, datetime]:
    pedacos = [(p.split(" -->")[0], e["created_at"]) for e in escritos for p in e["body"].split("<!-- odin:")[1:]]
    return {marca: quando(data) for marca, data in pedacos}


def _do_robo(caminho: str) -> list[dict]:
    """Só valem a issue e os comentários escritos pelo robô deste repositório: a issue é pública."""
    achados, pagina = [], 1
    while lote := gh(f"{caminho}per_page=100&page={pagina}"):
        achados += [x for x in lote if x["user"]["login"] == ROBO]
        pagina += 1
        if len(lote) < 100:
            break
    return achados


def _valor(marcas: dict[str, datetime], nome: str) -> str:
    return next((m[len(nome) + 1:] for m in marcas if m.startswith(nome + ":")), "")


def issue_aberta() -> tuple[int, Estado] | None:
    issues = [i for i in _do_robo(f"repos/{REPO}/issues?state=open&labels=odin-nuvens&") if "pull_request" not in i]
    if not issues:
        return None
    marcas = _marcas([issues[0], *_do_robo(f"repos/{REPO}/issues/{issues[0]['number']}/comments?")])
    return issues[0]["number"], Estado(quando(_valor(marcas, "inicio")), quando(_valor(marcas, "prazo")), marcas)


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


def _por_horario(execucoes: list[dict], coletor: str, periodo: Periodo) -> dict[str, list[dict]]:
    grupos: dict[str, list[dict]] = {}
    agendadas = [e for e in execucoes if e["coletor"] == coletor and e["agendado_para"]]
    for e in agendadas:
        if periodo.vale(quando(e["agendado_para"])):
            grupos.setdefault(e["agendado_para"], []).append(e)
    return grupos


def medir(grupos: dict[str, list[dict]], previstas: int) -> Pontualidade:
    ultimos = [g[-1]["status"] for g in grupos.values()]  # vale a última tentativa de cada horário
    atrasos = [(quando(g[0]["inicio"]) - quando(a)).total_seconds() / 60 for a, g in grupos.items()]
    return Pontualidade(previstas, len(grupos), ultimos.count("sucesso") + ultimos.count("inalterado"),
                        ultimos.count("falha_parcial"), ultimos.count("falha"), atrasos)


def pontualidade_nuvem(pasta: Path, nuvem: str, periodo: Periodo) -> dict[str, Pontualidade]:
    execucoes, horarios = _json(pasta, nuvem, "execucoes"), _json(pasta, nuvem, "horarios")
    if execucoes is None or horarios is None:
        return {}
    crons = {h["metadata"]["name"]: h["spec"]["schedule"] for h in horarios["items"]}
    return {c: medir(_por_horario(execucoes, c, periodo), periodo.previstas(crons[c])) for c in PRODUCAO}


def horario_producao(cron: str, criado: datetime) -> datetime | None:
    """O GitHub não informa o horário de origem: vale o último previsto antes do início, em até oito dias."""
    antes = previstos(cron, criado - timedelta(days=8), criado)
    return antes[-1] if antes else None


def pontualidade_producao(periodo: Periodo) -> dict[str, Pontualidade]:
    saida = {}
    for coletor, cron in CRON_PRODUCAO.items():
        pares = [(horario_producao(cron, quando(r["created_at"])), r) for r in execucoes_producao(coletor, periodo.inicio)]
        # Uma execução atrasada de um horário anterior ao teste não conta como feita dentro dele.
        dentro = [(h, r) for h, r in pares if h and periodo.vale(h)]
        fins = [r["conclusion"] for _, r in dentro if r["conclusion"]]
        boas = fins.count("success")
        atrasos = [(quando(r["created_at"]) - h).total_seconds() / 60 for h, r in dentro]
        saida[coletor] = Pontualidade(periodo.previstas(cron), len(dentro), boas, 0, len(fins) - boas, atrasos)
    return saida


def _custo_por_servico(filtro: dict, inicio: datetime, agora: datetime) -> dict[str, float]:
    r = subprocess.run(["aws", "ce", "get-cost-and-usage", "--time-period", f"Start={inicio.date()},End={agora.date() + timedelta(days=1)}",
                        "--granularity", "DAILY", "--metrics", "UnblendedCost", "--group-by", "Type=DIMENSION,Key=SERVICE",
                        "--filter", json.dumps(filtro), "--output", "json"], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[:200])
    total: dict[str, float] = {}
    for g in (g for dia in json.loads(r.stdout)["ResultsByTime"] for g in dia["Groups"]):
        total[g["Keys"][0]] = total.get(g["Keys"][0], 0) + float(g["Metrics"]["UnblendedCost"]["Amount"])
    return total


def fatura_aws(inicio: datetime, agora: datetime) -> list[str]:
    credito = {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Credit"]}}
    try:
        uso, creditos = _custo_por_servico({"Not": credito}, inicio, agora), _custo_por_servico(credito, inicio, agora)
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


def _periodos(estado: Estado, agora: datetime) -> dict[str, Periodo]:
    m = estado.marcas
    comum = Periodo(m.get("implantado", estado.inicio), min(agora, m.get("encerrado", agora)))
    pausa = (m["pausado"], m.get("religado", agora)) if "pausado" in m else None
    return {"gke": comum._replace(pausa=pausa), "eks": comum, "producao": comum}


def tabela_pontualidade(pasta: Path, estado: Estado, agora: datetime) -> list[str]:
    periodos = _periodos(estado, agora)
    fontes = {nome: pontualidade_nuvem(pasta, n, periodos[n]) for n, nome in NUVENS.items()}
    fontes["GitHub (produção)"] = pontualidade_producao(periodos["producao"])
    achados = [(c, onde, dados[c]) for c in PRODUCAO for onde, dados in fontes.items() if c in dados]
    return ["| Coletor | Onde | Previstas | Iniciadas | Boas | Parciais | Falhas | Em andamento | Sem início | Atraso mediano / maior |", "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
            *(f"| {c} | {onde} | {p.previstas} | {p.feitas} | {p.boas} | {p.parciais} | {p.falhas} | {p.feitas - p.boas - p.parciais - p.falhas} | {max(p.previstas - p.feitas, 0)} | {_minutos(p.atrasos)} |" for c, onde, p in achados), "",
            "Boas, parciais e falhas são o resultado final de cada horário, depois das repetições. Sem início é horário que já passou e ainda não começou: atraso, não falha."]


def _linha_tentativas(onde: str, grupo: list[dict]) -> str:
    passos = " → ".join(f"{quando(e['inicio']):%H:%M:%S} {e['status']}" for e in grupo)
    fim = "recuperada" if grupo[-1]["status"] in ("sucesso", "inalterado") else "não recuperada"
    return f"| {onde} | {grupo[0]['coletor']} | {quando(grupo[0]['agendado_para']):%d/%m %H:%M} | {len(grupo)} | {passos} | {fim} |"


def tabela_tentativas(pasta: Path, estado: Estado, agora: datetime) -> list[str]:
    """Horários em que alguma tentativa não foi boa, com a sequência completa."""
    periodos = _periodos(estado, agora)
    grupos = [(nome, g) for n, nome in NUVENS.items() for c in PRODUCAO for g in _por_horario(_json(pasta, n, "execucoes") or [], c, periodos[n]).values()]
    linhas = [_linha_tentativas(nome, g) for nome, g in grupos if any(e["status"].startswith("falha") for e in g)]
    if not linhas:
        return ["Nenhuma coleta agendada precisou de nova tentativa."]
    return ["| Onde | Coletor | Horário (UTC) | Tentativas | Sequência | Resultado |", "|---|---|---|---:|---|---|", *linhas]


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


VAZIO = {"versoes": "–", "coletado_em": "–", "sha256_dados": None}


def _linha_arquivo(nome: str, g: dict, a: dict) -> str:
    if None in (g["sha256_dados"], a["sha256_dados"]):
        igual = "–"
    else:
        igual = "sim" if g["sha256_dados"] == a["sha256_dados"] else "não"
    return f"| `{nome}` | {g['versoes']} | {a['versoes']} | {g['coletado_em'][:16]} | {a['coletado_em'][:16]} | {igual} |"


def tabela_arquivos(pasta: Path) -> list[str]:
    google, aws = ({a["arquivo"]: a for a in _json(pasta, n, "arquivos") or []} for n in NUVENS)
    return ["| Arquivo | Versões Google | Versões AWS | Última Google | Última AWS | Mesmo dado agora |", "|---|---:|---:|---|---|---|",
            *(_linha_arquivo(n, google.get(n, VAZIO), aws.get(n, VAZIO)) for n in sorted(google.keys() | aws.keys()))]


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


def _iguais(pasta: Path) -> list[str]:
    return ["### Mesmas imagens nas duas nuvens", *_trecho(pasta, "digests.txt", "Os códigos das imagens estão no comentário de implantação.")]


def _copias(pasta: Path) -> list[str]:
    return ["### Cópias cruzadas", *_trecho(pasta, "copias-cruzadas.txt", "**Não concluídas nesta execução.**")]


def _historicos(pasta: Path) -> list[str]:
    return [linha for n, nome in NUVENS.items() for linha in (f"### Histórico: {nome}", *_trecho(pasta, f"{n}/historico-conferido.json", "**Não conferido.**"))]


def _limpeza(pasta: Path) -> list[str]:
    return ["", "### Limpeza", *_trecho(pasta, "limpeza.txt", "**Limpeza não confirmada. O desligamento automático segue ativo; veja o log.**")]


TITULOS = {"implantado": "Implantação concluída", "diario": "Relatório do dia", "pausado": "Google desligado para o teste de continuidade",
           "religado": "Google religado", "encerrado": "Relatório final", "conferido": "Conferência após o encerramento"}
SECOES = {"implantado": ("iguais", "copias", "historicos", "coletas", "custo"), "diario": ("coletas", "continuidade", "custo", "fatura"),
          "pausado": ("copias", "continuidade", "custo"), "religado": ("coletas", "continuidade", "custo"),
          "encerrado": ("iguais", "copias", "coletas", "continuidade", "limpeza", "custo", "fatura"), "conferido": ("limpeza", "custo", "fatura")}


def montar(tipo: str, pasta: Path, estado: Estado, agora: datetime) -> str:
    escrever = {
        "iguais": lambda: _iguais(pasta), "copias": lambda: _copias(pasta), "historicos": lambda: _historicos(pasta), "limpeza": lambda: _limpeza(pasta),
        "coletas": lambda: ["### Coletas", *tabela_pontualidade(pasta, estado, agora), "", "### Tentativas com falha", *tabela_tentativas(pasta, estado, agora), "",
                            "### Falhas de fonte, por tentativa", *tabela_falhas(pasta), "", "### Dados", *tabela_arquivos(pasta)],
        "continuidade": lambda: ["", "### Continuidade", *continuidade(pasta, estado)],
        "custo": lambda: ["", "### Custo", *tabela_custo(estado, agora)], "fatura": lambda: ["", *fatura_aws(estado.inicio, agora)]}
    partes = [f"## {TITULOS[tipo]}: {agora:%d/%m/%Y %H:%M} UTC", os.environ.get("ODIN_AVISO", ""), ""]
    return "\n".join(partes + [linha for s in SECOES[tipo] for linha in escrever[s]()])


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


def _acao(achada: tuple[int, Estado] | None, pedida: str) -> str:
    if not achada and pedida not in ("automatica", "implantar"):
        raise SystemExit("Não há teste em andamento.")
    if pedida != "automatica":
        return pedida
    return decidir(achada[1], datetime.now(UTC)) if achada else "nada"


def comando_decidir() -> None:
    achada = issue_aberta()
    acao = _acao(achada, os.environ.get("ODIN_ACAO") or "automatica")
    marcas = achada[1].marcas if achada else {}
    google = "pausado" not in marcas or "religado" in marcas
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
        f.write(f"acao={acao}\ngoogle_ligado={str(google).lower()}\nretrato={_valor(marcas, 'retrato')}\n")
    print("Ação:", acao)


def _marcas_novas(tipo: str, pasta: Path) -> list[str]:
    if tipo == "diario":
        return [f"diario:{datetime.now(UTC).date()}"]
    if os.environ.get("ODIN_AVISO"):  # algo faltou: sem a marca, o passo será repetido
        return []
    if tipo == "pausado":
        return [tipo, "retrato:" + (pasta / "retrato-pausa.sha256").read_text().strip()]
    return [tipo]


def publicar(tipo: str, pasta: Path) -> None:
    numero, estado = issue_aberta()
    texto = montar(tipo, pasta, estado, datetime.now(UTC))
    (pasta / f"relatorio-{tipo}.md").write_text(texto, encoding="utf-8")
    marcas = "".join(f"<!-- odin:{m} -->" for m in _marcas_novas(tipo, pasta))
    execucao = f"https://github.com/{REPO}/actions/runs/{os.environ.get('GITHUB_RUN_ID', '')}"
    gh(f"repos/{REPO}/issues/{numero}/comments", "POST", body=f"{texto[:60000]}\n\n[Execução completa]({execucao})\n{marcas}")
    if tipo == "conferido":
        gh(f"repos/{REPO}/issues/{numero}", "PATCH", state="closed")


if __name__ == "__main__":
    comando, *resto = sys.argv[1:]
    {"abrir": abrir, "decidir": comando_decidir, "publicar": lambda t, p: publicar(t, Path(p))}[comando](*resto)
