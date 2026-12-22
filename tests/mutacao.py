"""Teste de mutação: os testes pegam um erro de verdade?

Para cada mutação (um erro plantado de propósito: trocar > por >=, mexer num limite, outro
arredondamento...), o script copia o projeto para uma pasta temporária, aplica a mutação e roda os
testes que deveriam notar. Se algum teste falha, a mutação foi "morta" (bom). Se tudo passa, ela
"sobreviveu": há uma regra que nenhum teste protege. O projeto original nunca é alterado.

    python tests/mutacao.py
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
TESTES = ["tests/test_caixa_preta.py", "tests/test_propriedades.py", "tests/test_estado_e_validacoes.py",
          "tests/test_contas_e_transacoes.py", "tests/test_cartoes.py", "tests/test_metas_e_listas.py"]

# (arquivo, trecho original, trecho mutante, o que a mutação simula)
MUTACOES = [
    ("api/dinheiro.py", "rounding=ROUND_HALF_UP", "rounding=ROUND_DOWN", "arredondamento para baixo dos centavos"),
    ("api/dinheiro.py", "Decimal(str(reais)) * 100", "Decimal(reais) * 100", "conversão de float sem passar por texto"),
    ("api/esquemas.py", "VALOR_MAXIMO = 1_000_000_000", "VALOR_MAXIMO = 1_000_000_001", "limite de R$ 1 bilhão afrouxado"),
    ("api/esquemas.py", "if abs(numero) > VALOR_MAXIMO:", "if abs(numero) >= VALOR_MAXIMO:", "limite de R$ 1 bilhão com >="),
    ("api/esquemas.py", "TAMANHO_TEXTO = 120", "TAMANHO_TEXTO = 121", "textos de 121 caracteres aceitos"),
    ("api/esquemas.py", "ANO_MINIMO, ANO_MAXIMO = 1900, 2100", "ANO_MINIMO, ANO_MAXIMO = 1899, 2100", "ano 1899 aceito"),
    ("api/esquemas.py", "ANO_MINIMO, ANO_MAXIMO = 1900, 2100", "ANO_MINIMO, ANO_MAXIMO = 1900, 2101", "ano 2101 aceito"),
    ("api/esquemas.py", "if not math.isfinite(numero):", "if False:", "NaN e Infinity aceitos"),
    ("api/esquemas.py", "if isinstance(valor, bool) or not isinstance(valor, (str, int, float)):\n            raise erro(f\"O campo '{campo}' precisa ser um número.\")",
     "if not isinstance(valor, (str, int, float)):\n            raise erro(f\"O campo '{campo}' precisa ser um número.\")",
     "true aceito como valor (EQUIVALENTE: float('True') também falha, a checagem é redundante)"),
    ("api/esquemas.py", "if not _FORMATO_DATA.fullmatch(texto):", "if False:", "datas fora do formato AAAA-MM-DD aceitas"),
    ("api/esquemas.py", "centavos = para_centavos(round(numero, 2))", "centavos = para_centavos(numero)", "frações de centavo não arredondadas"),
]


def rodar(pasta):
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "-k", "v2 or not v1", *TESTES],
                       cwd=pasta, capture_output=True, text=True)
    return r.returncode


def main():
    ignorar = shutil.ignore_patterns("node_modules", ".git", "dados", "__pycache__", "*.db")
    with tempfile.TemporaryDirectory(prefix="meu-dinheiro-mutacao-") as tmp:
        pasta = Path(tmp) / "projeto"
        shutil.copytree(RAIZ, pasta, ignore=ignorar)
        (pasta / "dados").mkdir()
        assert rodar(pasta) == 0, "os testes precisam passar sem mutação"
        mortas = 0
        for arquivo, original, mutante, descricao in MUTACOES:
            alvo = pasta / arquivo
            texto = alvo.read_text(encoding="utf-8")
            assert texto.count(original) == 1, f"trecho não encontrado (ou repetido) em {arquivo}: {original!r}"
            alvo.write_text(texto.replace(original, mutante), encoding="utf-8")
            morta = rodar(pasta) != 0
            alvo.write_text(texto, encoding="utf-8")
            mortas += morta or "EQUIVALENTE" in descricao
            print(f"{'morta     ' if morta else 'SOBREVIVEU'}  {descricao}  ({arquivo})", flush=True)
        print(f"\n{mortas} de {len(MUTACOES)} mutações mortas pelos testes (ou equivalentes, marcadas).")
        sys.exit(0 if mortas == len(MUTACOES) else 1)


if __name__ == "__main__":
    main()
