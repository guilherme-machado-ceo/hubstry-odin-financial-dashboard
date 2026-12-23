"""python -m unittest discover -s infra/odin/testes  (os testes de banco exigem DATABASE_URL)"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from odin_infra import coletar, extracao as ex, historico  # noqa: E402

RAIZ = Path(__file__).resolve().parents[3]


def cripto(preco, quando="2026-12-20T10:00:00Z"):
    return json.dumps({"updatedAt": quando, "data": {"assets": [{"id": "bitcoin", "priceUsd": preco}]}}).encode()


class Extracao(unittest.TestCase):
    def test_arquivos_atuais_produzem_valores_validos(self):
        for arquivo, (valores, noticias) in ex.CATALOGO.items():
            p = json.loads((RAIZ / arquivo).read_bytes())
            v, n = list(valores(p)), list(noticias(p))
            self.assertTrue(v or n, arquivo)
            self.assertLessEqual({x.natureza for x in v}, {"observacao", "derivado", "estimativa", "previsao"})
            self.assertLessEqual({x.fonte for x in v}, set(ex.FONTES))

    def test_ausencia_nao_vira_zero(self):
        p = {"updatedAt": "2026-12-20T10:00:00Z", "data": {"tokenizedCarbon": [{"name": "X", "tvlUsd": None}]}}
        self.assertEqual(list(ex.rwa(p)), [])

    def test_hash_dos_dados_ignora_so_o_carimbo(self):
        a, b = json.loads(cripto(1)), json.loads(cripto(1, "2026-12-21T10:00:00Z"))
        self.assertEqual(ex.sha256_dados(a), ex.sha256_dados(b))
        self.assertNotEqual(ex.sha256_dados(a), ex.sha256_dados(json.loads(cripto(2))))


class Classificacao(unittest.TestCase):
    def test_falha_isolada_com_saida_zero_vira_parcial(self):
        log = "OK  stablecoins.json <- X\nSKIP crypto-market: HTTP 503 — snapshot anterior mantido (se houver)."
        itens = coletar.falhas_no_log(log)
        self.assertEqual(itens["crypto-market"][0], "fonte_indisponivel")
        self.assertEqual(coletar.resumir({**itens, "stablecoins": ("atualizado", None)}), "falha_parcial")

    def test_tentativa_recuperada_nao_e_falha(self):
        self.assertEqual(coletar.falhas_no_log("FAIL quotes ptax Olinda #1 9ms: HTTP 500\nOK quotes ptax Olinda #2 9ms"), {})

    def test_casos_reais_de_21_12_2026(self):
        self.assertEqual(coletar.classificar("RuntimeError: GET falhou: https://apisidra.ibge.gov.br/... — HTTP Error 403: Forbidden"), "fonte_indisponivel")

    def test_resumo(self):
        self.assertEqual(coletar.resumir({"a": ("inalterado", None)}), "inalterado")
        self.assertEqual(coletar.resumir({"a": ("bloqueado_validacao", "x")}), "falha")


class Manifesto(unittest.TestCase):
    def test_adulteracao_e_marcador_ausente_sao_recusados(self):
        with tempfile.TemporaryDirectory() as d:
            pasta = Path(d)
            (pasta / "blobs").mkdir()
            dados = cripto(1)
            sha = ex.sha256(dados)
            (pasta / "blobs" / sha).write_bytes(dados)
            m = {"versoes": [{"sha256": sha, "bytes": len(dados)}]}
            (pasta / "manifest.json").write_text(json.dumps(m))
            with self.assertRaises(FileNotFoundError):
                historico.conferir(pasta)
            (pasta / "COMPLETED.json").write_text(json.dumps({"manifest_sha256": ex.sha256(historico.canonico(m))}))
            historico.conferir(pasta)
            (pasta / "blobs" / sha).write_bytes(cripto(2))
            with self.assertRaises(SystemExit):
                historico.conferir(pasta)


@unittest.skipUnless(os.environ.get("DATABASE_URL"), "sem banco")
class Banco(unittest.TestCase):
    ARQUIVO = "public/data/crypto-market.json"

    def setUp(self):
        import psycopg
        from odin_infra import banco
        self.pg, self.banco = psycopg, banco
        self.con = banco.conectar()
        self.con.execute("DROP SCHEMA IF EXISTS odin CASCADE")
        self.con.commit()
        banco.migrar(self.con)
        self.con.commit()

    def tearDown(self):
        self.con.rollback()
        self.con.close()

    def vigente(self):
        return self.con.execute("SELECT valor FROM observacao_vigente WHERE serie='cotacao.brent'").fetchone()[0]

    def test_idempotencia_e_mudanca(self):
        g = lambda b: self.banco.gravar(self.con, self.ARQUIVO, b)[1:]
        self.assertEqual(g(cripto(1)), (True, True))
        self.assertEqual(g(cripto(1)), (False, False))
        self.assertEqual(g(cripto(1, "2026-12-21T10:00:00Z")), (True, False))
        self.assertEqual(g(cripto(2, "2026-12-22T10:00:00Z")), (True, True))

    def test_revisao_preserva_valores_e_vigente_segue_a_coleta_mais_recente(self):
        for dia, valor in (("20", 80.0), ("21", 81.0), ("22", 80.0)):  # volta ao primeiro valor
            p = {"updatedAt": f"2026-12-{dia}T10:00:00Z", "data": {"brent": {"date": "2026-12-15", "value": valor}}}
            self.banco.gravar(self.con, "public/data/quotes.json", json.dumps(p).encode())
        self.assertEqual(self.vigente(), 80.0)
        self.assertEqual(self.con.execute("SELECT count(*) FROM observacao").fetchone()[0], 2)

    def test_fallback_e_arquivo_fora_do_catalogo_sao_recusados(self):
        with self.assertRaises(ValueError):
            self.banco.gravar(self.con, "src/lib/loadClimate.ts", b"{}")
        sid = self.banco.gravar(self.con, self.ARQUIVO, cripto(1))[0]
        with self.assertRaises(self.pg.errors.CheckViolation):
            self.con.execute("INSERT INTO observacao VALUES ('clima.x', now(), DEFAULT, 1, '°C', 'fallback', false, 'ecmwf', %s, now())", (sid,))

    def test_conteudo_adulterado_e_recusado(self):
        self.banco.gravar(self.con, self.ARQUIVO, cripto(1))
        with self.assertRaises(self.pg.errors.CheckViolation):
            self.con.execute("UPDATE snapshot SET conteudo = 'x'")

    def test_coletor_que_falha_por_partes_fica_registrado(self):
        """Reproduz fetch-data.mjs: uma fonte falha, o processo termina com 0."""
        falso = ("import pathlib;p=pathlib.Path('public/data');p.mkdir(parents=True,exist_ok=True);"
                 f"(p/'crypto-market.json').write_bytes({cripto(3)!r});print('SKIP stablecoins: HTTP 503 — mantido')")
        passo = coletar.Passo([sys.executable, "-c", falso], {n: f"public/data/{n}.json" for n in ("crypto-market", "stablecoins")})
        coletar.COLETORES["falso"] = [passo]
        self.con.commit()
        try:
            self.assertEqual(coletar.coletar("falso"), 2)
        finally:
            del coletar.COLETORES["falso"]
        self.assertEqual(self.con.execute("SELECT status, fim IS NOT NULL FROM execucao").fetchone(), ("falha_parcial", True))
        self.assertEqual(dict(self.con.execute("SELECT item, status FROM execucao_item").fetchall()),
                         {"crypto-market": "atualizado", "stablecoins": "fonte_indisponivel"})

    def test_arquivo_reprovado_na_validacao_nao_entra(self):
        falso = f"import pathlib;p=pathlib.Path('public/data');p.mkdir(parents=True,exist_ok=True);(p/'crypto-market.json').write_bytes({cripto(3)!r})"
        coletar.COLETORES["falso"] = [coletar.Passo([sys.executable, "-c", falso], {"crypto-market": self.ARQUIVO}, [sys.executable, "-c", "print('BLOQUEADO');raise SystemExit(1)"])]
        self.con.commit()
        try:
            self.assertEqual(coletar.coletar("falso"), 1)
        finally:
            del coletar.COLETORES["falso"]
        self.assertEqual(self.con.execute("SELECT count(*) FROM snapshot").fetchone()[0], 0)
        self.assertEqual(self.con.execute("SELECT status FROM execucao_item").fetchone()[0], "bloqueado_validacao")


if __name__ == "__main__":
    unittest.main()
