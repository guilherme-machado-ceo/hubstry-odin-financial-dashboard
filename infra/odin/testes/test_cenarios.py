"""Cada cenário só pode ser julgado pela execução dele. kubectl e psql são trocados por funções de teste."""
import subprocess
import unittest
from pathlib import Path

CENARIOS = Path(__file__).resolve().parent / "cenarios.sh"


def bash(corpo: str) -> str:
    r = subprocess.run(["bash", "-euo", "pipefail", "-c", f". '{CENARIOS}'\n{corpo}"], capture_output=True, text=True, timeout=30)
    return r.stdout.strip() + (f" [saída {r.returncode}] {r.stderr.strip()}" if r.returncode else "")


def julgar(condicao: str, registro: str, prazo: int = 5) -> str:
    return bash(f"""K() {{ printf '%s' '{condicao}'; }}; SQL() {{ printf '%s' '{registro}'; }}
marcar d1; PRAZO={prazo} terminar d1; estado banco d1""")


class Cenarios(unittest.TestCase):
    def test_distingue_falha_esperada_falta_de_registro_e_tempo_esgotado(self):
        self.assertEqual(julgar("Complete ", "1 | sucesso 0 | a=atualizado"), "Complete | 1 | sucesso 0 | a=atualizado")
        self.assertEqual(julgar("Failed ", "1 | falha 1 | a=falhou"), "Failed | 1 | falha 1 | a=falhou")
        self.assertEqual(julgar("Failed ", "sem registro"), "Failed | sem registro")
        self.assertEqual(julgar("", "sem término", 1), "tempo esgotado | sem término")

    def test_cada_job_tem_marca_propria_e_a_consulta_usa_a_dele(self):
        saida = bash("""SQL() { echo "$2"; }
marcar d1; marcar d2; nome_do_job d1; nome_do_job d2; registros banco d2 | grep -o 'to_timestamp([0-9]*'""")
        self.assertEqual(saida.split(), ["d1-10000001", "d2-10000002", "to_timestamp(10000002"])

    def test_cenario_nao_aguardado_nao_passa(self):
        self.assertTrue(bash("SQL() { echo '1 | sucesso 0 | x=atualizado'; }; marcar d1; estado banco d1").startswith("não aguardado"))

    def test_resultado_diferente_do_exigido_interrompe(self):
        self.assertIn("[saída 1]", bash("exigir titulo 'Complete | 1' 'Failed | sem registro'; echo seguiu"))


if __name__ == "__main__":
    unittest.main()
