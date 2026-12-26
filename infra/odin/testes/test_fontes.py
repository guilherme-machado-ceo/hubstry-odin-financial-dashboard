"""Gravações íntegras e relatório que aponta a fonte responsável. Sem rede e sem banco."""
import json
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

    def test_fonte_pelo_nome_do_item(self):
        e = execucao("diario", "falha_parcial", [("quotes.ptax", "SGS 10813 #2: HTTP 503"), ("stablecoins", "HTTP 503")])
        self.assertEqual(fontes.fontes_da_falha(e), ["bcb.gov.br", "stablecoins.llama.fi"])

    def test_sem_pista_diz_que_nao_sabe(self):
        self.assertEqual(fontes.fontes_da_falha(execucao("chuva", "falha", [("x", "y")])), ["não identificada no log"])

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
