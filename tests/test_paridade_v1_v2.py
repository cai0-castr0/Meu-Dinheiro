"""Paridade v1 × v2: milhares de pedidos aleatórios (válidos e inválidos) nas duas APIs,
começando dos mesmos dados de exemplo. Status, respostas de sucesso e o estado final
precisam ser iguais. Diferenças de propósito (regras novas da v2) ficam de fora:
- apagar meta com aportes pede confirmação: os pedidos sempre mandam {"confirmar": true};
- a v2 devolve também saldoInicial nas contas;
- id que não existe E corpo inválido: a v1 responde 404 (procura o registro antes) e a
  v2 responde 400 (o FastAPI valida o corpo antes). Os dois recusam e nada muda.
- finalizar a lista rápida com título só de espaços: a v1 recusa ("título obrigatório"),
  a v2 usa o título padrão "Compras do mercado", como já fazia com o título vazio.
Mensagens de erro são comparadas só quando um único campo está errado; com vários
errados, cada versão pode citar um campo diferente primeiro.
"""
import random

import pytest
from conftest import ApiV1, ApiV2

from backend import banco

pytestmark = pytest.mark.lento


class Gerador:
    def __init__(self, semente):
        self.r = random.Random(semente)

    def chance(self, p):
        return self.r.random() < p

    def escolher(self, lista):
        return self.r.choice(lista)

    def valor(self):
        if self.chance(0.75):
            v = round(self.r.random() * 500, 2)
            return str(v).replace(".", ",") if self.chance(0.3) else v
        return self.escolher([0, -5, "abc", "", None, True, "1e3", 0.004, 1e10, "12,345", " 7 ", [], {}, 999999999.99, 0.01])

    def data(self):
        if self.chance(0.85):
            return f"2026-{self.r.randint(1, 12):02d}-{self.r.randint(1, 28):02d}"
        return self.escolher(["2026-02-30", "2024-02-29", "2023-02-29", "1899-12-31", "2101-01-01", "21/12/2026", "", None,
                              20261221, "2026-13-01", "2026-1-5"])

    def texto(self):
        if self.chance(0.85):
            return self.escolher(["Mercado", "Padaria do Zé", "Conta 💰", "  espaços  ", "Ação & reação"]) + f" {self.r.randint(0, 99)}"
        return self.escolher(["", "   ", None, 123, True, "x" * 121, "x" * 120, "🙂" * 120, ["a"]])

    def pedido(self, e):
        ids = lambda lista: [x["id"] for x in lista]  # noqa: E731
        algum = lambda lista: self.escolher(ids(lista)) if lista and self.chance(0.9) else self.escolher([0, 9999, 123456789012345])  # noqa: E731
        cats = [c["key"] for c in e["categorias"]]
        prios = ["Alta", "Média", "Baixa", "", None, "Urgente"]

        def origem():
            if self.chance(0.6):
                return {"origemTipo": "conta", "origemId": algum(e["contas"])}
            if self.chance(0.9):
                return {"origemTipo": "cartao", "origemId": algum(e["cartoes"])}
            return {"origemTipo": self.escolher(["pix", None]), "origemId": self.escolher([1, "1", "x", None])}

        def transacao():
            tipo = "expense" if self.chance(0.7) else ("income" if self.chance(0.9) else self.escolher(["despesa", None]))
            cat = (self.escolher(["salario", "freelance", "outros_r", "moradia"]) if tipo == "income"
                   else self.escolher(cats) if self.chance(0.9) else self.escolher(["salario", "inexistente", ""]))
            return {"titulo": self.texto(), "valor": self.valor(), "data": self.data(), "categoria": cat, "tipo": tipo, **origem()}

        def pagamento():
            c = self.escolher(e["cartoes"]) if e["cartoes"] else {"id": 1, "limiteUsado": 1}
            return ("POST", f"/cartoes/{c['id']}/pagamentos",
                    {"valor": c["limiteUsado"] if self.chance(0.5) else self.valor(),
                     "contaId": algum(e["contas"]) if self.chance(0.9) else self.escolher([None, "1", "x"]),
                     "data": self.data() if self.chance(0.7) else None})

        def desfazer():
            pagos = [(c["id"], p["id"]) for c in e["cartoes"] for p in c["pagamentos"]]
            c, p = self.escolher(pagos) if pagos and self.chance(0.9) else (algum(e["cartoes"]), 9999)
            return ("DELETE", f"/cartoes/{c}/pagamentos/{p}", None)

        def meta():
            return {"titulo": self.texto(), "valorAlvo": self.valor(), "valorAtual": self.valor() if self.chance(0.5) else None,
                    "categoria": self.escolher(cats + ["", None, "salario"]), "dataLimite": self.data() if self.chance(0.7) else "",
                    "prioridade": self.escolher(prios)}

        def planejada():
            return {"nome": self.texto(), "categoria": self.escolher(cats + ["", None, "freelance"]),
                    "valorEstimado": self.valor() if self.chance(0.7) else "", "dataDesejada": self.data() if self.chance(0.7) else None,
                    "prioridade": self.escolher(prios), "comprado": self.chance(0.3)}

        ops = [
            (6, lambda: ("POST", "/transacoes", transacao())),
            (3, lambda: ("PUT", f"/transacoes/{algum(e['transacoes'])}", transacao())),
            (3, lambda: ("DELETE", f"/transacoes/{algum(e['transacoes'])}", None)),
            (2, lambda: ("POST", "/contas", {"nome": self.texto(), "saldo": self.valor()})),
            (1, lambda: ("PUT", f"/contas/{algum(e['contas'])}", {"nome": self.texto(), "saldo": self.valor()})),
            (1, lambda: ("DELETE", f"/contas/{algum(e['contas'])}", None)),
            (2, lambda: ("POST", "/cartoes", {"nome": self.texto(), "limiteTotal": self.valor(),
                                              "limiteUsado": self.valor() if self.chance(0.5) else 0,
                                              "fechamento": self.escolher([1, 10, 31, 0, 32, "5", 5.5, None]),
                                              "vencimento": self.escolher([1, 20, 31, 0, "x", None])})),
            (1, lambda: ("PUT", f"/cartoes/{algum(e['cartoes'])}", {"nome": self.texto(), "limiteTotal": self.valor(),
                                                                    "limiteUsado": self.valor(), "fechamento": 10, "vencimento": 20})),
            (1, lambda: ("DELETE", f"/cartoes/{algum(e['cartoes'])}", None)),
            (4, pagamento),
            (2, desfazer),
            (1, lambda: ("PUT", f"/categorias/{self.escolher(cats + ['salario', 'nao_existe'])}", {"limiteMensal": self.valor()})),
            (2, lambda: ("POST", "/metas", meta())),
            (1, lambda: ("PUT", f"/metas/{algum(e['metas'])}", meta())),
            (1, lambda: ("DELETE", f"/metas/{algum(e['metas'])}", {"confirmar": True})),
            (3, lambda: ("POST", f"/metas/{algum(e['metas'])}/aportes",
                         {"valor": self.valor(), "contaId": algum(e["contas"]) if self.chance(0.9) else self.escolher([None, "1", "x"])})),
            (2, lambda: ("POST", "/compras-planejadas", planejada())),
            (1, lambda: ("PUT", f"/compras-planejadas/{algum(e['comprasPlanejadas'])}", planejada())),
            (1, lambda: ("POST", f"/compras-planejadas/{algum(e['comprasPlanejadas'])}/alternar", None)),
            (1, lambda: ("DELETE", f"/compras-planejadas/{algum(e['comprasPlanejadas'])}", None)),
            (2, lambda: ("POST", "/compras-rapidas", {"nome": self.texto(), "quantidade": self.escolher([1, 2, 6, 0, -1, "3", 2.5, None])})),
            (3, lambda: ("PUT", f"/compras-rapidas/{algum(e['comprasRapidas'])}",
                         {"valorReal": self.valor()} if self.chance(0.6) else {"marcado": self.chance(0.6)})),
            (1, lambda: ("DELETE", f"/compras-rapidas/{algum(e['comprasRapidas'])}", None)),
            (1, lambda: ("POST", "/compras-rapidas/finalizar", {**origem(), "categoria": self.escolher(cats + [None]),
                                                                "titulo": self.texto() if self.chance(0.5) else ""})),
            (1, lambda: ("POST", "/sincronizar", {})),
        ]
        alvo = self.r.random() * sum(p for p, _ in ops)
        for peso, f in ops:
            alvo -= peso
            if alvo < 0:
                return f()
        return ops[0][1]()


def _normalizar(estado):
    for c in estado["contas"]:
        c.pop("saldoInicial", None)
    estado["sincronizacao"].pop("configurada", None)
    return estado


def _iguais(a, b):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(a - b) <= 0.005
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_iguais(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_iguais(x, y) for x, y in zip(a, b, strict=True))
    return a == b


@pytest.mark.parametrize("semente", [1, 2, 3, 4, 5, 6])
def test_pedidos_aleatorios_dao_o_mesmo_resultado(semente, pasta_banco, cliente_v2):
    banco.inicializar()
    v1, v2 = ApiV1(), ApiV2(cliente_v2)
    v1.ok("POST", "/migracao/nada")
    v2.ok("POST", "/migracao/nada")
    assert _iguais(_normalizar(v1.estado()), _normalizar(v2.estado())), "dados de exemplo diferentes"
    g = Gerador(semente)
    aceitos = recusados = 0
    for i in range(500):
        estado = v1.estado()
        metodo, caminho, corpo = g.pedido(estado)
        titulo = (corpo or {}).get("titulo")
        if caminho == "/compras-rapidas/finalizar" and isinstance(titulo, str) and not titulo.strip():
            corpo["titulo"] = ""  # só espaços é a diferença de propósito descrita no topo
        s1, r1 = v1.pedir(metodo, caminho, corpo)
        s2, r2 = v2.pedir(metodo, caminho, corpo)
        contexto = f"pedido {i}: {metodo} {caminho} {corpo!r}"
        ordem_diferente = (s1, s2) == (404, 400)
        assert s1 == s2 or ordem_diferente, f"{contexto}\n  v1 {s1} {r1}\n  v2 {s2} {r2}"
        if s1 == 200:
            aceitos += 1
            assert _iguais(r1, r2), f"{contexto}\n  v1 {r1}\n  v2 {r2}"
        else:
            recusados += 1
        if i % 50 == 49:
            assert _iguais(_normalizar(v1.estado()), _normalizar(v2.estado())), f"estados diferentes depois do {contexto}"
    assert _iguais(_normalizar(v1.estado()), _normalizar(v2.estado()))
    assert aceitos > 100 and recusados > 100
