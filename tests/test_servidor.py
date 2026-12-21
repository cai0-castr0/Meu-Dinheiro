"""Teste de estresse do servidor Python (backend/ + servidor HTTP de verdade).

Roda num banco temporário: o seu dados/meu-dinheiro.db nunca é tocado.

    py -m unittest discover -s tests -v

Cobre: proteções do servidor, regras de negócio de cada tela, concorrência
(muitos pedidos ao mesmo tempo), volume grande de dados e a sincronização com
a Pluggy contra uma Pluggy falsa que roda dentro do próprio teste.
"""
import json
import threading
import time
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import ambiente

PASTA = ambiente.banco_temporario()

from backend import banco, pluggy, rotas  # noqa: E402


def setUpModule():
    global SERVIDOR, PORTA
    rotas.Manipulador.log_message = lambda *a: None  # sem uma linha no terminal por pedido
    SERVIDOR = rotas.Servidor(("127.0.0.1", 0), rotas.Manipulador)
    PORTA = SERVIDOR.server_address[1]
    threading.Thread(target=SERVIDOR.serve_forever, daemon=True).start()


def tearDownModule():
    SERVIDOR.shutdown()
    SERVIDOR.server_close()
    ambiente.limpar(PASTA)


def pedir(metodo, caminho, corpo=None, cabecalhos=None, bruto=None):
    """Faz um pedido ao servidor de teste e devolve (status, resposta em JSON ou texto)."""
    con = HTTPConnection("127.0.0.1", PORTA, timeout=30)
    h = {"Host": f"localhost:{PORTA}"}
    dados = bruto
    if corpo is not None:
        dados = json.dumps(corpo).encode("utf-8")
        h["Content-Type"] = "application/json"
    h.update(cabecalhos or {})
    con.request(metodo, caminho, body=dados, headers=h)
    r = con.getresponse()
    texto = r.read().decode("utf-8", "replace")
    con.close()
    try:
        return r.status, json.loads(texto)
    except ValueError:
        return r.status, texto


def estado():
    return pedir("GET", "/api/estado")[1]


def hoje():
    return date.today().isoformat()


class Protecoes(unittest.TestCase):
    """O servidor só entrega o site e a API, e só para o próprio computador."""

    def test_arquivos_privados_nao_sao_servidos(self):
        for caminho in ["/dados/meu-dinheiro.db", "/backend/banco.py", "/servidor.py", "/backend/esquema.sql",
                        "/../servidor.py", "/js/../backend/banco.py", "/js/%2e%2e/backend/banco.py",
                        "/css/..%2f..%2fservidor.py", "/js/%00", "/README.md", "/.git/config", "/js/", "/tests/ambiente.py"]:
            with self.subTest(caminho=caminho):
                self.assertEqual(pedir("GET", caminho)[0], 404)

    def test_site_e_servido(self):
        for caminho in ["/", "/index.html", "/js/app.jsx", "/js/data/demo.js", "/css/styles.css"]:
            with self.subTest(caminho=caminho):
                self.assertEqual(pedir("GET", caminho)[0], 200)

    def test_host_e_origem(self):
        self.assertEqual(pedir("GET", "/api/estado", cabecalhos={"Host": "evil.com"})[0], 421)
        self.assertEqual(pedir("GET", "/", cabecalhos={"Host": f"meudinheiro.evil.com:{PORTA}"})[0], 421)
        self.assertEqual(pedir("POST", "/api/contas", {"nome": "x", "saldo": 1}, {"Origin": "https://evil.com"})[0], 403)
        self.assertEqual(pedir("POST", "/api/contas", {"nome": "x", "saldo": 1}, {"Origin": "null"})[0], 403)
        st, r = pedir("POST", "/api/contas", {"nome": "Origem ok", "saldo": 1}, {"Origin": f"http://localhost:{PORTA}"})
        self.assertEqual(st, 200)
        pedir("DELETE", f"/api/contas/{r['id']}")

    def test_corpo_invalido(self):
        self.assertEqual(pedir("POST", "/api/contas", bruto=b'{"nome":"x","saldo":1}', cabecalhos={"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(pedir("POST", "/api/contas", bruto=b"{nao e json", cabecalhos={"Content-Type": "application/json"})[0], 400)
        self.assertEqual(pedir("POST", "/api/contas", bruto=b'{"nome":"x","saldo":NaN}', cabecalhos={"Content-Type": "application/json"})[0], 400)
        self.assertEqual(pedir("POST", "/api/contas", bruto=b"[1,2]", cabecalhos={"Content-Type": "application/json"})[0], 400)
        self.assertEqual(pedir("POST", "/api/contas", bruto=b"\xff\xfe", cabecalhos={"Content-Type": "application/json"})[0], 400)
        # Corpo acima de 1 MB: o servidor recusa só pelo Content-Length, sem ler o corpo. Por isso o
        # pedido manda só os cabeçalhos (mandar 1,1 MB de verdade dava "broken pipe" de vez em quando,
        # porque o servidor responde 413 e fecha a conexão antes de o cliente terminar de enviar).
        con = HTTPConnection("127.0.0.1", PORTA, timeout=30)
        con.putrequest("POST", "/api/contas", skip_host=True)
        con.putheader("Host", f"localhost:{PORTA}")
        con.putheader("Content-Type", "application/json")
        con.putheader("Content-Length", "1100000")
        con.endheaders()
        self.assertEqual(con.getresponse().status, 413)
        con.close()

    def test_metodos_e_rotas(self):
        self.assertEqual(pedir("HEAD", "/")[0], 405)
        self.assertEqual(pedir("GET", "/api/nao-existe")[0], 404)
        self.assertEqual(pedir("POST", "/api/estado", {})[0], 404)
        self.assertEqual(pedir("DELETE", "/api/contas/99999999999999999999")[0], 404)

    def test_sem_exportacao_nem_importacao(self):
        """Regra do Caio: não existe rota para baixar ou subir os dados em JSON/SQL."""
        for metodo, caminho in [("GET", "/api/exportar"), ("GET", "/api/export"), ("POST", "/api/importar"),
                                ("GET", "/api/backup"), ("GET", "/api/dump")]:
            self.assertEqual(pedir(metodo, caminho, {} if metodo == "POST" else None)[0], 404)
        # A única entrada de dados em lote é a migração automática do localStorage da versão
        # antiga, que só vale uma vez: depois de marcada, é recusada para sempre.
        pedir("POST", "/api/migracao/nada")
        st, r = pedir("POST", "/api/migracao/localstorage", {"contas": [{"id": 1, "nome": "x"}]})
        self.assertEqual(st, 409)


class RegrasDeNegocio(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        pedir("POST", "/api/migracao/nada")
        cls.conta = pedir("POST", "/api/contas", {"nome": "Conta teste", "saldo": "1000,00"})[1]["id"]
        cls.cartao = pedir("POST", "/api/cartoes", {"nome": "Cartão teste", "limiteTotal": 500, "limiteUsado": 0, "fechamento": 5, "vencimento": 12})[1]["id"]

    def saldo(self):
        return next(c["saldo"] for c in estado()["contas"] if c["id"] == self.conta)

    def usado(self):
        return next(c["limiteUsado"] for c in estado()["cartoes"] if c["id"] == self.cartao)

    def tx(self, **campos):
        base = {"titulo": "Teste", "valor": 10, "data": hoje(), "categoria": "alimentacao", "tipo": "expense",
                "origemTipo": "conta", "origemId": self.conta}
        base.update(campos)
        return pedir("POST", "/api/transacoes", base)

    def test_virgula_e_ponto(self):
        _, c = pedir("POST", "/api/contas", {"nome": "Vírgula", "saldo": "1000,50"})
        self.assertEqual(next(x["saldo"] for x in estado()["contas"] if x["id"] == c["id"]), 1000.5)
        pedir("DELETE", f"/api/contas/{c['id']}")
        antes = self.saldo()
        st, r = self.tx(valor="13,40")
        self.assertEqual(st, 200)
        self.assertAlmostEqual(self.saldo(), antes - 13.4, places=2)
        pedir("DELETE", f"/api/transacoes/{r['id']}")
        self.assertAlmostEqual(self.saldo(), antes, places=2)

    def test_editar_transacao_move_o_dinheiro_certo(self):
        antes_conta, antes_cartao = self.saldo(), self.usado()
        _, r = self.tx(valor=100)
        # muda para o cartão: o dinheiro volta para a conta e entra no cartão
        st, _ = pedir("PUT", f"/api/transacoes/{r['id']}", {"titulo": "Movida", "valor": 80, "data": hoje(), "categoria": "lazer",
                                                            "tipo": "expense", "origemTipo": "cartao", "origemId": self.cartao})
        self.assertEqual(st, 200)
        self.assertAlmostEqual(self.saldo(), antes_conta, places=2)
        self.assertAlmostEqual(self.usado(), antes_cartao + 80, places=2)
        pedir("DELETE", f"/api/transacoes/{r['id']}")
        self.assertAlmostEqual(self.usado(), antes_cartao, places=2)

    def test_limite_do_cartao(self):
        st, r = self.tx(valor=501, origemTipo="cartao", origemId=self.cartao)
        self.assertEqual(st, 400)
        self.assertIn("Limite insuficiente", r["erro"])
        self.assertEqual(self.tx(tipo="income", categoria="salario", origemTipo="cartao", origemId=self.cartao)[0], 400)

    def test_validacoes(self):
        casos = [
            dict(valor=0), dict(valor=-5), dict(valor="abc"), dict(valor=True), dict(valor=1e10), dict(valor="nan"),
            dict(data="2026-02-30"), dict(data="21/12/2026"), dict(data="1800-01-01"), dict(titulo="   "),
            dict(titulo="x" * 121), dict(categoria="salario"), dict(categoria="nao_existe"), dict(tipo="pix"),
            dict(origemId=999999), dict(origemTipo="boleto"), dict(origemId="1; DROP TABLE contas"),
        ]
        antes = estado()
        for campos in casos:
            with self.subTest(**{k: str(v) for k, v in campos.items()}):
                self.assertEqual(self.tx(**campos)[0], 400)
        depois = estado()
        self.assertEqual(antes["transacoes"], depois["transacoes"])
        self.assertEqual(antes["contas"], depois["contas"])

    def test_injecao_sql_vira_texto(self):
        st, r = pedir("POST", "/api/contas", {"nome": "x'); DROP TABLE contas; --", "saldo": 0})
        self.assertEqual(st, 200)
        self.assertTrue(any(c["nome"] == "x'); DROP TABLE contas; --" for c in estado()["contas"]))
        pedir("DELETE", f"/api/contas/{r['id']}")

    def test_conta_com_transacoes_nao_apaga(self):
        _, r = self.tx()
        self.assertEqual(pedir("DELETE", f"/api/contas/{self.conta}")[0], 409)
        pedir("DELETE", f"/api/transacoes/{r['id']}")

    def test_metas_e_aportes(self):
        _, m = pedir("POST", "/api/metas", {"titulo": "Meta teste", "valorAlvo": 300, "valorAtual": 50, "prioridade": "Alta"})
        antes = self.saldo()
        st, r = pedir("POST", f"/api/metas/{m['id']}/aportes", {"valor": 1000, "contaId": self.conta})
        self.assertEqual((st, r["aplicado"]), (200, 250))  # só o que falta para o alvo
        self.assertAlmostEqual(self.saldo(), antes - 250, places=2)
        self.assertEqual(pedir("POST", f"/api/metas/{m['id']}/aportes", {"valor": 1, "contaId": self.conta})[0], 400)  # já atingida
        self.assertEqual(pedir("PUT", f"/api/metas/{m['id']}", {"titulo": "Meta", "valorAlvo": 100})[0], 400)  # abaixo do guardado
        st, r = pedir("DELETE", f"/api/metas/{m['id']}")
        self.assertEqual(r["devolvido"], 250)  # os 50 iniciais não saíram de conta nenhuma
        self.assertAlmostEqual(self.saldo(), antes, places=2)

    def test_aporte_sem_saldo(self):
        _, c = pedir("POST", "/api/contas", {"nome": "Quase vazia", "saldo": 5})
        _, m = pedir("POST", "/api/metas", {"titulo": "Meta", "valorAlvo": 100})
        st, r = pedir("POST", f"/api/metas/{m['id']}/aportes", {"valor": 6, "contaId": c["id"]})
        self.assertEqual(st, 400)
        self.assertIn("Saldo insuficiente", r["erro"])
        pedir("DELETE", f"/api/metas/{m['id']}")
        pedir("DELETE", f"/api/contas/{c['id']}")

    def test_lista_rapida(self):
        for item in estado()["comprasRapidas"]:
            pedir("DELETE", f"/api/compras-rapidas/{item['id']}")
        ids = [pedir("POST", "/api/compras-rapidas", {"nome": n, "quantidade": 1})[1]["id"] for n in ("A", "B", "C")]
        pedir("PUT", f"/api/compras-rapidas/{ids[0]}", {"valorReal": "10,50", "marcado": True})
        pedir("PUT", f"/api/compras-rapidas/{ids[1]}", {"valorReal": 4.5, "marcado": True})
        pedir("PUT", f"/api/compras-rapidas/{ids[2]}", {"valorReal": 99})  # não marcado: fica fora
        antes = self.saldo()
        st, r = pedir("POST", "/api/compras-rapidas/finalizar", {"origemTipo": "conta", "origemId": self.conta, "categoria": "alimentacao"})
        self.assertEqual((st, r["total"]), (200, 15))
        self.assertAlmostEqual(self.saldo(), antes - 15, places=2)
        self.assertEqual([i["id"] for i in estado()["comprasRapidas"]], [ids[2]])
        self.assertEqual(pedir("POST", "/api/compras-rapidas/finalizar", {"origemTipo": "conta", "origemId": self.conta, "categoria": "alimentacao"})[0], 400)


class Concorrencia(unittest.TestCase):
    """Muitos pedidos ao mesmo tempo nunca perdem nem duplicam dinheiro."""

    def test_200_receitas_simultaneas(self):
        _, c = pedir("POST", "/api/contas", {"nome": "Concorrência", "saldo": 0})

        def receita(i):
            return pedir("POST", "/api/transacoes", {"titulo": f"R{i}", "valor": 1.01, "data": hoje(), "categoria": "salario",
                                                     "tipo": "income", "origemTipo": "conta", "origemId": c["id"]})[0]
        with ThreadPoolExecutor(max_workers=40) as ex:
            status = list(ex.map(receita, range(200)))
        self.assertEqual(status, [200] * 200)
        saldo = next(x["saldo"] for x in estado()["contas"] if x["id"] == c["id"])
        self.assertAlmostEqual(saldo, 202.0, places=2)

    def test_cartao_nunca_passa_do_limite(self):
        _, k = pedir("POST", "/api/cartoes", {"nome": "Disputado", "limiteTotal": 100, "limiteUsado": 0})

        def compra(i):
            return pedir("POST", "/api/transacoes", {"titulo": f"C{i}", "valor": 7, "data": hoje(), "categoria": "compras",
                                                     "tipo": "expense", "origemTipo": "cartao", "origemId": k["id"]})[0]
        with ThreadPoolExecutor(max_workers=30) as ex:
            status = list(ex.map(compra, range(60)))
        self.assertEqual(status.count(200), 14)  # 14 x 7 = 98; a 15ª passaria de 100
        usado = next(x["limiteUsado"] for x in estado()["cartoes"] if x["id"] == k["id"])
        self.assertAlmostEqual(usado, 98, places=2)

    def test_aportes_simultaneos_nao_passam_do_alvo(self):
        _, c = pedir("POST", "/api/contas", {"nome": "Aportes", "saldo": 10000})
        _, m = pedir("POST", "/api/metas", {"titulo": "Disputada", "valorAlvo": 1000})
        with ThreadPoolExecutor(max_workers=25) as ex:
            list(ex.map(lambda i: pedir("POST", f"/api/metas/{m['id']}/aportes", {"valor": 70, "contaId": c["id"]}), range(50)))
        e = estado()
        meta = next(x for x in e["metas"] if x["id"] == m["id"])
        saldo = next(x["saldo"] for x in e["contas"] if x["id"] == c["id"])
        self.assertAlmostEqual(meta["valorAtual"], 1000, places=2)
        self.assertAlmostEqual(saldo, 9000, places=2)
        self.assertAlmostEqual(sum(a["valor"] for a in meta["aportes"]), 1000, places=2)


class Volume(unittest.TestCase):

    def test_cinco_mil_transacoes(self):
        _, c = pedir("POST", "/api/contas", {"nome": "Volume", "saldo": 0})
        inicio = date.today() - timedelta(days=720)
        with ThreadPoolExecutor(max_workers=16) as ex:
            status = list(ex.map(lambda i: pedir("POST", "/api/transacoes", {
                "titulo": f"Lançamento {i}", "valor": 1 + (i % 50), "data": (inicio + timedelta(days=i % 720)).isoformat(),
                "categoria": "salario", "tipo": "income", "origemTipo": "conta", "origemId": c["id"]})[0], range(5000)))
        self.assertEqual(set(status), {200})
        t0 = time.perf_counter()
        e = estado()
        duracao = time.perf_counter() - t0
        self.assertGreaterEqual(len(e["transacoes"]), 5000)
        self.assertLess(duracao, 3, "GET /api/estado ficou lento com 5 mil transações")
        saldo = next(x["saldo"] for x in e["contas"] if x["id"] == c["id"])
        self.assertAlmostEqual(saldo, sum(1 + (i % 50) for i in range(5000)), places=2)


# --------------------------------------------------------------- Pluggy falsa
TRANSACOES_FALSAS = {
    "conta-1": [
        {"id": "t1", "description": "PIX RECEBIDO", "amount": 1500, "date": "2026-12-10T12:00:00.000Z", "status": "POSTED",
         "category": "Salary", "categoryId": "01010000"},
        {"id": "t2", "description": "MERCADO", "amount": -230.5, "date": "2026-12-11T02:30:00.000Z", "status": "POSTED",
         "categoryId": "10000000", "merchant": {"name": "Mercado Bom"}},
        {"id": "t3", "description": "TRANSF MESMA TITULARIDADE", "amount": -500, "date": "2026-12-12T12:00:00Z", "status": "POSTED",
         "categoryId": "04000000"},
        {"id": "t4", "description": "PENDENTE", "amount": -10, "date": "2026-12-13T12:00:00Z", "status": "PENDING", "categoryId": "11000000"},
    ],
    "cartao-1": [
        {"id": "c1", "description": "LOJA 3/10", "amount": 100, "date": "2026-10-05T12:00:00Z", "status": "POSTED", "categoryId": "08000000",
         "creditCardMetadata": {"installmentNumber": 3, "totalInstallments": 10, "purchaseDate": "2026-10-05T12:00:00Z"}},
        {"id": "c2", "description": "PAGAMENTO FATURA", "amount": -800, "date": "2026-12-05T12:00:00Z", "status": "POSTED", "categoryId": "05100000"},
        {"id": "c3", "description": "UBER", "amount": 23.9, "date": "2026-12-14T12:00:00Z", "status": "POSTED", "categoryId": "19050000"},
    ],
}


class PluggyFalsa(BaseHTTPRequestHandler):
    recusar = False

    def log_message(self, *a):
        pass

    def _responder(self, status, dados):
        corpo = json.dumps(dados).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_POST(self):
        tamanho = int(self.headers.get("Content-Length") or 0)
        dados = json.loads(self.rfile.read(tamanho) or b"{}")
        if PluggyFalsa.recusar or dados.get("clientSecret") != "segredo":
            return self._responder(401, {"message": "unauthorized"})
        self._responder(200, {"apiKey": "chave-teste"})

    def do_GET(self):
        if self.headers.get("X-API-KEY") != "chave-teste":
            return self._responder(403, {})
        from urllib.parse import parse_qs, urlparse
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path == "/items/item-1":
            return self._responder(200, {"id": "item-1", "status": "UPDATED", "connector": {"name": "Banco Falso"}})
        if url.path.startswith("/items/"):
            return self._responder(404, {})
        if url.path == "/accounts":
            return self._responder(200, {"totalPages": 1, "results": [
                {"id": "conta-1", "type": "BANK", "name": "Conta Corrente", "balance": 4321.09},
                {"id": "cartao-1", "type": "CREDIT", "name": "Cartão Gold", "balance": 900,
                 "creditData": {"creditLimit": 5000, "availableCreditLimit": 4100, "balanceCloseDate": "2026-12-28T00:00:00Z",
                                "balanceDueDate": "2027-01-05T00:00:00Z"}},
            ]})
        if url.path == "/v2/transactions":
            lista = TRANSACOES_FALSAS[q["accountId"]]
            # duas páginas, para testar o cursor "next"
            if "after" not in q:
                return self._responder(200, {"results": lista[:2], "next": f"?accountId={q['accountId']}&after=2"})
            return self._responder(200, {"results": lista[2:], "next": None})
        self._responder(404, {})


class Sincronizacao(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.pluggy = ThreadingHTTPServer(("127.0.0.1", 0), PluggyFalsa)
        threading.Thread(target=cls.pluggy.serve_forever, daemon=True).start()
        pluggy.ARQUIVO_CONFIG.write_text(json.dumps({
            "clientId": "id", "clientSecret": "segredo", "itemIds": ["item-1"],
            "urlApi": f"http://127.0.0.1:{cls.pluggy.server_address[1]}"}), encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.pluggy.shutdown()
        cls.pluggy.server_close()
        pluggy.ARQUIVO_CONFIG.unlink(missing_ok=True)

    def sincronizar(self):
        return pedir("POST", "/api/sincronizar")

    def test_fluxo_completo(self):
        self.assertTrue(estado()["sincronizacao"]["configurada"])
        st, r = self.sincronizar()
        self.assertEqual(st, 200, r)
        self.assertEqual((r["novas"], r["contas"], r["cartoes"]), (4, 1, 1))  # t1, t2, c1, c3
        e = estado()
        conta = next(c for c in e["contas"] if c["nome"] == "Banco Falso · Conta Corrente")
        cartao = next(c for c in e["cartoes"] if c["nome"] == "Banco Falso · Cartão Gold")
        self.assertEqual((conta["saldo"], conta["sincronizada"]), (4321.09, True))
        self.assertEqual((cartao["limiteTotal"], cartao["limiteUsado"], cartao["fechamento"], cartao["vencimento"]), (5000, 900, 28, 5))  # datas à meia-noite UTC são só datas: não voltam um dia
        do_banco = {t["titulo"]: t for t in e["transacoes"] if t["sincronizada"]}
        self.assertEqual(do_banco["PIX RECEBIDO"]["categoria"], "salario")
        self.assertEqual(do_banco["Mercado Bom"]["data"], "2026-12-10")  # 02:30 UTC = 23:30 do dia anterior em Brasília
        self.assertEqual(do_banco["LOJA 3/10 (3/10)"]["data"], "2026-12-05")  # parcela 3 = compra + 2 meses
        self.assertEqual(do_banco["UBER"]["categoria"], "transporte")
        self.assertNotIn("TRANSF MESMA TITULARIDADE", do_banco)
        self.assertNotIn("PENDENTE", do_banco)
        self.assertNotIn("PAGAMENTO FATURA", do_banco)

        # de novo: nada duplica
        self.assertEqual(self.sincronizar()[1]["novas"], 0)

        # transação do banco não mexe no saldo, só muda título/categoria, e apagada não volta
        t = do_banco["Mercado Bom"]
        self.assertEqual(pedir("PUT", f"/api/transacoes/{t['id']}", {**t, "valor": 1})[0], 400)
        self.assertEqual(pedir("PUT", f"/api/transacoes/{t['id']}", {**t, "titulo": "Mercado do bairro", "categoria": "compras"})[0], 200)
        self.assertEqual(pedir("DELETE", f"/api/transacoes/{t['id']}")[0], 200)
        conta_depois = next(c for c in estado()["contas"] if c["id"] == conta["id"])
        self.assertEqual(conta_depois["saldo"], 4321.09)
        self.assertEqual(self.sincronizar()[1]["novas"], 0)

        # nome editado no painel continua; saldo volta a ser o do banco
        pedir("PUT", f"/api/contas/{conta['id']}", {"nome": "Minha conta", "saldo": 1})
        self.sincronizar()
        conta_final = next(c for c in estado()["contas"] if c["id"] == conta["id"])
        self.assertEqual((conta_final["nome"], conta_final["saldo"]), ("Minha conta", 4321.09))

    def test_credencial_errada(self):
        PluggyFalsa.recusar = True
        try:
            st, r = self.sincronizar()
        finally:
            PluggyFalsa.recusar = False
        self.assertEqual(st, 502)
        self.assertIn("recusou", r["erro"])


if __name__ == "__main__":
    unittest.main()
