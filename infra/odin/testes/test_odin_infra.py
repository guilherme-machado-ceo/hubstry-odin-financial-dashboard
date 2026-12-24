"""python -m unittest discover -s infra/odin/testes  (os testes de banco exigem DATABASE_URL)"""
import json
import os
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "nuvens"))
import relatorio  # noqa: E402
from odin_infra import coletar, copia, extracao as ex, historico  # noqa: E402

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
        banco.criar_papel_coletor(self.con, "teste")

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

    def simultaneas(self, *gravacoes):
        """Executa cada gravação numa conexão própria, largando juntas; devolve resultados e erros."""
        largada, saidas = threading.Barrier(len(gravacoes)), [None] * len(gravacoes)

        def uma(i, itens):
            with self.banco.conectar() as con:
                con.commit()
                largada.wait()
                try:
                    saidas[i] = [self.banco.gravar(con, a, c)[1] for a, c in itens]
                    con.commit()
                except self.pg.Error as e:
                    con.rollback()
                    saidas[i] = e
        linhas = [threading.Thread(target=uma, args=(i, g)) for i, g in enumerate(gravacoes)]
        [t.start() for t in linhas]
        [t.join(30) for t in linhas]
        return saidas

    def test_gravacoes_simultaneas_do_mesmo_arquivo(self):
        for rodada in range(15):
            dados = [(self.ARQUIVO, cripto(rodada, f"2026-11-{rodada + 1:02d}T10:00:00Z"))]
            saidas = self.simultaneas(*[dados] * 8)
            self.assertEqual(sorted(map(str, saidas)), ["[False]"] * 7 + ["[True]"])
        self.assertEqual(self.con.execute("SELECT count(*) FROM snapshot").fetchone()[0], 15)

    def test_arquivos_diferentes_com_a_mesma_serie_nao_travam(self):
        """quotes.json e open-markets.json alimentam cotacao.brent e cotacao.wti."""
        mercados = json.loads((RAIZ / "src/data/generated/open-markets.json").read_bytes())
        for dia in range(1, 16):
            quando, data = f"2026-11-{dia:02d}T10:00:00Z", f"2026-10-{dia:02d}"
            mercados["retrievedAt"] = quando
            for nome in ("brent", "wti"):
                mercados["oil"][nome]["latest"] = {"date": data, "value": 80}
            cotacoes = {"updatedAt": quando, "data": {n: {"date": data, "value": 80} for n in ("wti", "brent")}}
            saidas = self.simultaneas([("public/data/quotes.json", json.dumps(cotacoes).encode())],
                                      [("src/data/generated/open-markets.json", json.dumps(mercados).encode())])
            self.assertEqual(saidas, [[True], [True]])

    def test_retrato_percebe_mudanca_em_qualquer_coluna(self):
        from odin_infra.conferir import retrato
        self.banco.gravar(self.con, self.ARQUIVO, cripto(1))
        self.con.commit()
        antes = retrato(self.con)
        self.assertEqual(set(antes), {"fonte", "execucao", "execucao_item", "snapshot", "snapshot_commit", "observacao", "noticia", "(estrutura)"})
        for sql in ("UPDATE fonte SET licenca='x' WHERE id='bcb'", "UPDATE observacao SET unidade='x'", "UPDATE snapshot SET sha256_dados=repeat('0',64)",
                    "ALTER TABLE noticia ALTER titulo DROP NOT NULL", "DROP INDEX observacao_snapshot"):
            self.con.execute(sql)
            self.assertNotEqual(retrato(self.con), antes, sql)
            self.con.rollback()
        self.assertEqual(retrato(self.con), antes)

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

    def test_coletor_acrescenta_mas_nao_apaga_nem_altera(self):
        self.con.execute("SET ROLE odin_coletor")
        self.banco.gravar(self.con, self.ARQUIVO, cripto(1))
        self.con.commit()
        for proibido in ("DELETE FROM snapshot", "UPDATE observacao SET valor=0", "DROP TABLE noticia", "ALTER TABLE fonte ADD x int"):
            with self.assertRaises(self.pg.errors.InsufficientPrivilege), self.con.transaction():
                self.con.execute(proibido)
        self.con.execute("RESET ROLE")


class Copia(unittest.TestCase):
    def test_guarda_as_mais_novas_e_a_marca_confere(self):
        with tempfile.TemporaryDirectory() as t:
            for i in range(copia.MANTER_LOCAIS + 3):
                nome, dados = f"odin-202612{i:02}T000000Z.dump", bytes([i])
                copia.enviar(t, nome, dados)
                copia.enviar(t, nome + ".sha256", f"{ex.sha256(dados)}  {nome}".encode())
            dumps = sorted(Path(t).glob("*.dump"))
            self.assertEqual((len(dumps), dumps[0].name), (copia.MANTER_LOCAIS, "odin-20261203T000000Z.dump"))
            self.assertEqual(len(list(Path(t).glob("*.sha256"))), copia.MANTER_LOCAIS)


class Nuvens(unittest.TestCase):
    INICIO = datetime(2026, 12, 24, 12, tzinfo=timezone.utc)

    def estado(self, **horas):
        marcas = {k.replace("_", ":", 1): self.INICIO + timedelta(hours=h) for k, h in horas.items()}
        return relatorio.Estado(self.INICIO, self.INICIO + timedelta(days=7), marcas)

    def acao(self, hora, **horas):
        return relatorio.decidir(self.estado(**horas), self.INICIO + timedelta(hours=hora))

    def test_sequencia_dos_sete_dias(self):
        self.assertEqual(self.acao(5), "nada")
        self.assertEqual(self.acao(5, implantado=2), "diario")
        self.assertEqual(self.acao(73, implantado=2), "pausar")
        self.assertEqual(self.acao(80, implantado=2, pausado=73), "diario")
        self.assertEqual(self.acao(94, implantado=2, pausado=73), "religar")
        self.assertEqual(self.acao(100, implantado=2, pausado=73, religado=94), "diario")
        self.assertEqual(self.acao(157, implantado=2, pausado=73, religado=94), "encerrar")
        self.assertEqual(self.acao(158, encerrado=157), "nada")
        self.assertEqual(self.acao(194, encerrado=157), "conferir")

    def test_encerra_mesmo_sem_implantacao_ou_no_meio_da_pausa(self):
        self.assertEqual(self.acao(160), "encerrar")
        self.assertEqual(self.acao(160, implantado=2, pausado=150), "encerrar")

    def test_custo_no_prazo_fica_abaixo_do_teto_mesmo_sem_creditos(self):
        prazo = self.INICIO + timedelta(days=7)
        self.assertLess(relatorio.soma(relatorio.custo(self.estado(), prazo)), relatorio.TETO)
        com_pausa = relatorio.custo(self.estado(pausado=73, religado=94), prazo)
        self.assertLess(relatorio.soma(com_pausa), relatorio.soma(relatorio.custo(self.estado(), prazo)))

    def test_marcas_de_terceiros_nao_contam(self):
        def gh(caminho, *_, **__):
            robo, outro = {"login": relatorio.ROBO}, {"login": "alguem"}
            data = "2026-12-24T12:00:00Z"
            if "comments" in caminho:
                return [{"user": outro, "body": "<!-- odin:encerrado -->", "created_at": data}, {"user": robo, "body": "<!-- odin:implantado -->", "created_at": data}]
            return [{"number": 9, "user": outro, "body": "<!-- odin:prazo:2030-01-01T00:00:00Z -->", "created_at": data},
                    {"number": 7, "user": robo, "body": "<!-- odin:inicio:2026-12-24T12:00:00Z --><!-- odin:prazo:2026-12-31T12:00:00Z -->", "created_at": data}]
        with mock.patch.object(relatorio, "gh", gh):
            numero, estado = relatorio.issue_aberta()
        self.assertEqual((numero, estado.prazo.day, "implantado" in estado.marcas, "encerrado" in estado.marcas), (7, 31, True, False))

    def test_horario_previsto_vem_do_nome_do_job(self):
        t = datetime(2026, 12, 25, 2, 17, tzinfo=timezone.utc)
        self.assertEqual(coletar.horario_agendado(f"diario-{int(t.timestamp()) // 60}"), t)
        self.assertIsNone(coletar.horario_agendado("primeira-diario"))
        self.assertTrue(relatorio.dispara("17 2 * * *", t))
        self.assertEqual(len(relatorio.previstos("23 9,21 * * *", self.INICIO, self.INICIO + timedelta(days=2))), 4)

    def test_relatorio_final_com_execucoes(self):
        with tempfile.TemporaryDirectory() as t:
            estado = self.estado(implantado=2, pausado=73, religado=94, encerrado=157)
            for n, hora in (("gke", 2), ("eks", 4)):
                (Path(t) / n).mkdir()
                feitas = [{"coletor": "diario", "ambiente": n, "inicio": f"2026-12-{d}T0{hora}:18:00+00:00", "status": "falha_parcial", "agendado_para": f"2026-12-{d}T0{hora}:17:00+00:00"} for d in (25, 26, 28)]
                feitas.append({**feitas[0], "inicio": f"2026-12-25T0{hora}:19:30+00:00", "status": "sucesso"})
                feitas.sort(key=lambda e: e["inicio"])
                dados = {"execucoes": feitas, "horarios": {"items": [{"metadata": {"name": c}, "spec": {"schedule": f"17 {hora} * * *"}} for c in relatorio.PRODUCAO]},
                         "falhas": [{"coletor": "diario", "inicio": "x", "item": "news", "status": "falhou", "detalhe": "HTTP 429 | <x> @alguem"}],
                         "arquivos": [{"arquivo": "a.json", "sha256_dados": "1", "coletado_em": "2026-12-28T02:18:00", "versoes": 3}]}
                for nome, valor in dados.items():
                    (Path(t) / n / f"{nome}.json").write_text(json.dumps(valor))
            with mock.patch.object(relatorio, "execucoes_producao", return_value=[]), mock.patch.object(relatorio, "fatura_aws", return_value=["fatura"]):
                texto = relatorio.montar("encerrado", Path(t), estado, self.INICIO + timedelta(hours=157))
        self.assertIn("| diario | Google | 5 | 2 | 1 | 1 | 0 | 0 | 3 | 1 min / 1 min |", texto)
        self.assertIn("| diario | AWS | 6 | 3 | 1 | 2 | 0 | 0 | 3 | 1 min / 1 min |", texto)
        self.assertIn("HTTP 429 / &lt;x> (at)alguem | 1 | 1 |", texto)
        self.assertIn("| Google | diario | 25/12 02:17 | 2 | 02:18:00 falha_parcial → 02:19:30 sucesso | recuperada |", texto)
        self.assertIn("| AWS | diario | 26/12 04:17 | 1 | 04:18:00 falha_parcial | não recuperada |", texto)
        self.assertIn("Limpeza não confirmada", texto)

    def test_producao_separa_horario_anterior_atraso_e_falha(self):
        runs = {"previsao": [("2026-12-24T00:30:20Z", "success")], "diario": [("2026-12-24T13:40:00Z", None)], "oceano": [("2026-12-24T16:00:00Z", "failure")]}
        def lista(coletor, _):
            return [{"created_at": t, "conclusion": c} for t, c in runs.get(coletor, [])]
        periodo = relatorio.Periodo(datetime(2026, 12, 23, 22, 6, tzinfo=timezone.utc), datetime(2026, 12, 24, 17, tzinfo=timezone.utc))
        with mock.patch.object(relatorio, "execucoes_producao", lista):
            p = relatorio.pontualidade_producao(periodo)
        self.assertEqual(p["previsao"][:5], (1, 0, 0, 0, 0))  # a execução das 00:30 era do horário de 20:23, antes do teste
        self.assertEqual(p["diario"][:5], (1, 1, 0, 0, 0))
        self.assertEqual(p["oceano"][:5], (1, 1, 0, 0, 1))


if __name__ == "__main__":
    unittest.main()
