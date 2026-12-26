"""Gravações íntegras e relatório que aponta a fonte responsável. Sem rede e sem banco."""
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fontes  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from odin_infra.coletar import COLETORES  # noqa: E402

GRAVACAO = Path(__file__).resolve().parent / "gravacao"
TEMAS = fontes.TEMAS
SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"


def execucao(coletor, status, itens=(), log=""):
    return {"coletor": coletor, "status": status, "inicio": "2026-12-26T10:00:00Z", "segundos": 1, "log": log,
            "itens": [{"item": i, "status": "fonte_indisponivel", "detalhe": d} for i, d in itens]}


class Gravacoes(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(tempfile.mkdtemp()) / "g"
        shutil.copytree(GRAVACAO, self.pasta)
        self.addCleanup(shutil.rmtree, self.pasta.parent)
        self.manifesto = json.loads((self.pasta / "manifesto.json").read_text(encoding="utf-8"))

    def salvar(self):
        (self.pasta / "manifesto.json").write_text(json.dumps(self.manifesto), encoding="utf-8")

    def test_do_repositorio_estao_integras(self):
        self.assertEqual(fontes.conferir_gravacoes(GRAVACAO), [])

    def test_byte_alterado_e_percebido(self):
        alvo = self.pasta / self.manifesto["respostas"][0]["arquivo"]
        alvo.write_bytes(alvo.read_bytes() + b" ")
        self.assertIn("conteúdo não confere", fontes.conferir_gravacoes(self.pasta)[0])

    def test_recorte_nao_declarado_e_percebido(self):
        next(r for r in self.manifesto["respostas"] if r["recorte"])["recorte"] = None
        self.salvar()
        self.assertIn("sem declarar recorte", fontes.conferir_gravacoes(self.pasta)[0])

    def test_origem_ausente_e_arquivo_solto_sao_percebidos(self):
        del self.manifesto["respostas"][0]["coletado_em"]
        self.salvar()
        (self.pasta / "solto.txt").write_text("x")
        self.assertEqual(len(fontes.conferir_gravacoes(self.pasta)), 2)


class Relatorio(unittest.TestCase):
    def test_aponta_o_satelite_e_nao_o_ibge(self):
        """Linhas reais de 26/12/2026: o IBGE respondeu e o serviço de satélite não."""
        log = ("[agro] IBGE/SIDRA tabela 6588 (LSPA)\n[agro] MODIS NDVI Sorriso (MT)\n"
               "[agro]   falhou: GET falhou: https://modis.ornl.gov/rst/api/v1/MOD13Q1/dates?latitude=-12.55&longitude=-55.72 — The read operation timed out\n"
               "[agro] BLOQUEADO — 1 problema(s); nada foi gravado:")
        texto, falhou = fontes.relatar([execucao("agro", "falha", [("agro", "BLOQUEADO")], log)])
        self.assertTrue(falhou)
        self.assertIn("| agro | modis.ornl.gov | agro |", texto)
        self.assertNotIn("ibge", texto)

    def fontes_por_item(self, itens, log=""):
        e = execucao("diario", "falha_parcial", itens, log)
        return {i["item"]: fontes.fonte_do_item(e, i) for i in e["itens"]}

    def test_cada_tema_de_noticias_aponta_o_google_news(self):
        for tema in TEMAS:
            with self.subTest(tema=tema):
                texto, falhou = fontes.relatar([execucao("diario", "falha_parcial", [(tema, "HTTP 429")])])
                self.assertTrue(falhou)
                self.assertIn(f"| diario | news.google.com | {tema} | fonte_indisponivel | HTTP 429 |", texto)

    def test_temas_sao_os_do_coletor(self):
        """Tema novo ou renomeado em fetch-news.mjs precisa entrar em NOMES."""
        coletor = (SCRIPTS / "fetch-news.mjs").read_text(encoding="utf-8")
        feeds = dict(re.findall(r'\["([^"]+)", "https://([^/"]+)/', coletor))
        self.assertEqual(feeds, dict.fromkeys(TEMAS, "news.google.com"))
        self.assertEqual({t: fontes.NOMES.get(t) for t in feeds}, feeds)

    def test_falhas_simultaneas_ficam_cada_uma_com_a_sua_fonte(self):
        itens = [("quotes.ptax", "SGS 10813 #2: HTTP 503"), ("stablecoins", "HTTP 503"), (TEMAS[2], "HTTP 429"), ("quotes.brent", "fetch failed")]
        log = "SKIP stablecoins: HTTP 503\nFAIL quotes ptax GET https://olinda.bcb.gov.br/x HTTP 503\nSKIP Oil / Brent / petroyuan: HTTP 429"
        self.assertEqual(self.fontes_por_item(itens, log), {
            "quotes.ptax": "bcb.gov.br", "stablecoins": "stablecoins.llama.fi", TEMAS[2]: "news.google.com", "quotes.brent": "fred.stlouisfed.org"})

    def test_cada_serie_de_mercados_aponta_a_sua_fonte(self):
        esperado = dict.fromkeys(fontes.SERIES_FRED, "fred.stlouisfed.org") | {"TRM-COP": "www.datos.gov.co"}
        for serie, servidor in esperado.items():
            with self.subTest(serie=serie):
                self.assertEqual(self.fontes_por_item([(f"serie.{serie}", "HTTP 503")]), {f"serie.{serie}": servidor})

    def test_series_sao_as_do_coletor(self):
        """Série nova ou renomeada em fetch-open-markets.mjs precisa entrar na lista."""
        coletor = (SCRIPTS / "fetch-open-markets.mjs").read_text(encoding="utf-8")
        ids = set(re.findall(r'\bid(?: =|:) "([^"]+)"|\bfred\("([^"]+)"|\["(?:brent|wti)", "([^"]+)"', coletor))
        self.assertEqual({a or b or c for a, b, c in ids}, {*fontes.SERIES_FRED, "TRM-COP"})
        self.assertEqual(coletor.count("https://fred.stlouisfed.org/graph/"), 1)
        self.assertEqual(coletor.count("https://www.datos.gov.co/resource/"), 1)

    def test_mercados_e_noticias_falham_juntos_sem_misturar(self):
        mercados = execucao("mercados", "falha_parcial", [("serie.DEXBZUS", "HTTP 503"), ("serie.TRM-COP", "fetch failed")])
        diario = execucao("diario", "falha_parcial", [(t, "HTTP 429") for t in TEMAS] + [("news", "o coletor terminou sem gravar o arquivo"), ("stablecoins", "HTTP 503")])
        texto, _ = fontes.relatar([mercados, diario])
        for linha in ("| mercados | fred.stlouisfed.org | serie.DEXBZUS |", "| mercados | www.datos.gov.co | serie.TRM-COP |",
                      "| diario | news.google.com | news |", "| diario | stablecoins.llama.fi | stablecoins |"):
            self.assertIn(linha, texto)
        self.assertNotIn(fontes.DESCONHECIDA, texto)

    def test_news_sem_os_quatro_temas_fora_do_ar_fica_desconhecido(self):
        tres = self.fontes_por_item([(t, "HTTP 429") for t in TEMAS[:3]] + [("news", "sem arquivo")])
        self.assertEqual(tres["news"], fontes.DESCONHECIDA)
        self.assertEqual(self.fontes_por_item([("news", "gravação recusada: ValueError")]), {"news": fontes.DESCONHECIDA})
        defeito = execucao("diario", "falha", [(t, "xml inválido") for t in TEMAS] + [("news", "sem arquivo")])
        defeito["itens"][0]["status"] = "falhou"  # um tema respondeu, mas com conteúdo ruim
        self.assertEqual(fontes.fonte_do_item(defeito, defeito["itens"][-1]), fontes.DESCONHECIDA)

    def test_serie_nova_e_item_geral_de_mercados_ficam_desconhecidos(self):
        achadas = self.fontes_por_item([("serie.NOVA", "HTTP 503"), ("serie.TRM-COP", "HTTP 503"), ("open-markets", "Nenhuma série coletada")])
        self.assertEqual(achadas, {"serie.NOVA": fontes.DESCONHECIDA, "serie.TRM-COP": "www.datos.gov.co", "open-markets": fontes.DESCONHECIDA})

    def test_coletores_diferentes_nao_misturam_fontes(self):
        """O caso da issue #102."""
        agro = execucao("agro", "falha", [("agro", "BLOQUEADO")], "falhou: GET falhou: https://modis.ornl.gov/rst — timed out")
        texto, _ = fontes.relatar([agro, execucao("diario", "falha_parcial", [(TEMAS[2], "HTTP 429")])])
        self.assertIn("| agro | modis.ornl.gov | agro |", texto)
        self.assertIn(f"| diario | news.google.com | {TEMAS[2]} |", texto)

    def test_item_desconhecido_nao_herda_a_fonte_do_vizinho(self):
        log = "SKIP stablecoins: GET https://stablecoins.llama.fi/x HTTP 503\nSKIP item-novo: HTTP 503"
        self.assertEqual(self.fontes_por_item([("stablecoins", "HTTP 503"), ("item-novo", "HTTP 503")], log),
                         {"stablecoins": "stablecoins.llama.fi", "item-novo": fontes.DESCONHECIDA})

    def test_endereco_no_detalhe_vale_para_o_proprio_item(self):
        self.assertEqual(self.fontes_por_item([("a", "GET https://a.exemplo/x HTTP 500"), ("b", "HTTPSConnectionPool(host='b.exemplo', port=443)"), ("c", None)]),
                         {"a": "a.exemplo", "b": "b.exemplo", "c": fontes.DESCONHECIDA})

    def test_sem_pista_diz_que_nao_sabe(self):
        self.assertEqual(self.fontes_por_item([("x", "y")], "coleta iniciada em https://exemplo.org"), {"x": fontes.DESCONHECIDA})

    def test_tentativa_recuperada_nao_alerta(self):
        antes = execucao("diario", "falha_parcial", [("stablecoins", "HTTP 503")])
        depois = execucao("diario", "sucesso") | {"inicio": "2026-12-26T10:05:00Z"}
        outros = [execucao(c, "inalterado") for c in fontes.COLETORES if c != "diario"]
        self.assertFalse(fontes.relatar([depois, antes, *outros])[1])

    def test_so_aprova_seis_coletores_com_estado_explicito(self):
        seis = [execucao(c, "sucesso") for c in fontes.COLETORES]
        self.assertFalse(fontes.relatar(seis)[1])
        self.assertTrue(fontes.relatar([])[1])
        texto, falhou = fontes.relatar(seis[1:])
        self.assertTrue(falhou)
        self.assertIn("sem registro de agro", texto)
        for estado in ("em_andamento", "falha_parcial", "falha", "", None, "Sucesso"):
            with self.subTest(estado=estado):
                texto, falhou = fontes.relatar([*seis[1:], execucao("agro", estado)])
                self.assertTrue(falhou)
                self.assertIn("| agro | não identificada no log | execução |", texto)

    def test_lista_dos_seis_e_a_do_executor(self):
        self.assertEqual(set(fontes.COLETORES), set(COLETORES))

    def test_evidencia_ilegivel_conta_como_falha(self):
        with tempfile.TemporaryDirectory() as pasta:
            alvo = Path(pasta) / "execucoes.json"
            self.assertTrue(fontes._relatar_arquivo(alvo)[1])
            for conteudo in ("", "{", "null", "{}", '[{"coletor": "agro"}]', '["agro"]'):
                alvo.write_text(conteudo)
                with self.subTest(conteudo=conteudo):
                    self.assertTrue(fontes._relatar_arquivo(alvo)[1])

    def test_texto_da_fonte_nao_quebra_a_tabela_nem_menciona_pessoas(self):
        texto, _ = fontes.relatar([execucao("diario", "falha", [("news", "a|b\n<script> @fulano")])])
        self.assertNotIn("@fulano", texto)
        self.assertNotIn("<script>", texto)


if __name__ == "__main__":
    unittest.main()
