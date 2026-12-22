"""A demo do navegador (js/data/demo.js sobre sql.js) responde igual à API v2.

Roda tests/paridade-demo.mjs, que faz pedidos aleatórios nas duas e compara a resposta
e o estado inteiro depois de cada um. Precisa de Node e do pacote sql.js."""
import os
import shutil
import subprocess
import sys

import pytest
from conftest import RAIZ, SEM_TRAVA_DO_NODE

pytestmark = [pytest.mark.lento, pytest.mark.skipif(shutil.which("node") is None, reason="precisa de Node (roda no CI)")]


@pytest.mark.parametrize("inicio", ["dados-iniciais", "seed"])
def test_demo_igual_a_api_v2(inicio):
    args = ["node", SEM_TRAVA_DO_NODE, str(RAIZ / "tests" / "paridade-demo.mjs"), "800", "20261221"] + (["--seed"] if inicio == "seed" else [])
    r = subprocess.run(args, capture_output=True, text=True, timeout=300, cwd=RAIZ,
                       env={**os.environ, "PYTHON": sys.executable})
    if "Cannot find module 'sql.js'" in r.stderr:
        pytest.skip("precisa do pacote sql.js (npm install sql.js ou NODE_PATH)")
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-2000:]
    assert "0 diferença(s)" in r.stdout
