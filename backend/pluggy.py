"""Conversa com a API da Pluggy (https://docs.pluggy.ai), que entrega os dados do
Open Finance Brasil. Só biblioteca padrão (urllib), nada para instalar.

Este módulo só BUSCA dados e devolve tudo já no formato do Meu Dinheiro. Quem
grava no banco é o sincronizacao.py. Ele roda fora da transação SQL, para que a
espera pela internet não segure a fila de gravação do SQLite.

Credenciais: ficam em dados/pluggy.json (fora do Git e fora do alcance do
navegador). O modelo está em backend/pluggy.exemplo.json.
"""
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

from .banco import PASTA_DADOS

ARQUIVO_CONFIG = PASTA_DADOS / "pluggy.json"
URL_API = "https://api.pluggy.ai"
TEMPO_LIMITE = 30           # segundos por pedido à Pluggy
DIAS_INICIAIS_PADRAO = 90   # na 1ª sincronização, quantos dias de histórico buscar
FUSO_BRASILIA = timezone(timedelta(hours=-3))  # o Brasil não tem horário de verão desde 2019


class ErroPluggy(Exception):
    """Falha que vira mensagem para o usuário (credencial errada, sem internet...)."""


# ------------------------------------------------------------- configuração
def ler_config():
    """Devolve o conteúdo de dados/pluggy.json, ou None se a integração não foi configurada."""
    if not ARQUIVO_CONFIG.exists():
        return None
    try:
        config = json.loads(ARQUIVO_CONFIG.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        raise ErroPluggy("O arquivo dados/pluggy.json não é um JSON válido.")
    if not isinstance(config, dict):
        raise ErroPluggy("O arquivo dados/pluggy.json precisa ser um objeto JSON.")
    itens = config.get("itemIds")
    if isinstance(itens, str):
        itens = [i.strip() for i in itens.split(",")]
    config["itemIds"] = [i for i in (itens or []) if isinstance(i, str) and i.strip()]
    if not config.get("clientId") or not config.get("clientSecret"):
        raise ErroPluggy("Preencha clientId e clientSecret em dados/pluggy.json.")
    if not config["itemIds"]:
        raise ErroPluggy("Coloque pelo menos um Item ID em itemIds, em dados/pluggy.json.")
    return config


def configurada():
    try:
        return ler_config() is not None
    except ErroPluggy:
        return False


# ------------------------------------------------------------------ cliente
class Cliente:
    def __init__(self, config):
        self.url = str(config.get("urlApi") or URL_API).rstrip("/")  # urlApi: só para testes
        self.client_id = str(config["clientId"]).strip()
        self.client_secret = str(config["clientSecret"]).strip()
        self.chave = None

    def _pedido(self, metodo, caminho, corpo=None, autenticar=True):
        cabecalhos = {"Content-Type": "application/json", "Accept": "application/json"}
        if autenticar:
            if self.chave is None:
                self._autenticar()
            cabecalhos["X-API-KEY"] = self.chave
        dados = json.dumps(corpo).encode("utf-8") if corpo is not None else None
        pedido = urllib.request.Request(self.url + caminho, data=dados, headers=cabecalhos, method=metodo)
        try:
            with urllib.request.urlopen(pedido, timeout=TEMPO_LIMITE) as resposta:
                return json.loads(resposta.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise ErroPluggy("A Pluggy recusou o clientId/clientSecret de dados/pluggy.json.")
            if e.code == 404:
                raise ErroPluggy("A Pluggy não encontrou um dos Item IDs de dados/pluggy.json.")
            if e.code == 429:
                raise ErroPluggy("A Pluggy pediu para esperar um pouco (muitos pedidos). Tente de novo em alguns minutos.")
            raise ErroPluggy(f"A Pluggy respondeu com erro {e.code}.")
        except (urllib.error.URLError, TimeoutError, OSError):
            raise ErroPluggy("Não foi possível falar com a Pluggy. Confira a internet.")
        except ValueError:
            raise ErroPluggy("A Pluggy mandou uma resposta que não deu para ler.")

    def _autenticar(self):
        resposta = self._pedido("POST", "/auth", {"clientId": self.client_id, "clientSecret": self.client_secret},
                                autenticar=False)
        self.chave = resposta.get("apiKey")
        if not self.chave:
            raise ErroPluggy("A Pluggy não devolveu a chave de acesso.")

    def item(self, item_id):
        return self._pedido("GET", "/items/" + urllib.parse.quote(item_id))

    def contas(self, item_id):
        resultados, pagina = [], 1
        while True:
            r = self._pedido("GET", "/accounts?" + urllib.parse.urlencode({"itemId": item_id, "page": pagina}))
            resultados += r.get("results") or []
            if pagina >= (r.get("totalPages") or 1):
                return resultados
            pagina += 1

    def transacoes(self, conta_id, desde):
        """Todas as transações da conta a partir de 'desde' (AAAA-MM-DD), seguindo o cursor 'next'."""
        resultados = []
        caminho = "/v2/transactions?" + urllib.parse.urlencode({"accountId": conta_id, "dateFrom": desde})
        for _ in range(200):  # trava de segurança: 200 páginas de 500 = 100 mil transações
            r = self._pedido("GET", caminho)
            resultados += r.get("results") or []
            proximo = r.get("next")
            if not proximo:
                return resultados
            # 'next' vem pronto para colar no fim da rota (ex.: "?accountId=...&after=...")
            caminho = "/v2/transactions" + (proximo if proximo.startswith("?") else "?" + proximo)
        return resultados


# ------------------------------------------------------------- conversões
def _dia_local(texto):
    """'2026-12-20T02:30:00.000Z' -> '2026-12-19' (no horário de Brasília); '2026-12-20T00:00:00Z' -> '2026-12-20'."""
    if not texto:
        return None
    try:
        instante = datetime.fromisoformat(str(texto).replace("Z", "+00:00"))
    except ValueError:
        return str(texto)[:10]
    if instante.tzinfo is None:
        return instante.date().isoformat()
    # Meia-noite em UTC é uma data sem hora (vencimento da fatura, muitas transações):
    # convertida para Brasília ela cairia às 21h do dia ANTERIOR. Fica o dia como veio.
    if instante.utcoffset() == timedelta(0) and instante.time() == datetime.min.time():
        return instante.date().isoformat()
    return instante.astimezone(FUSO_BRASILIA).date().isoformat()


def _somar_meses(dia_iso, meses):
    """Soma meses sem pular mês (31/01 + 1 mês = 28 ou 29/02)."""
    d = date.fromisoformat(dia_iso)
    total = d.month - 1 + meses
    ano, mes = d.year + total // 12, total % 12 + 1
    fim_do_mes = (date(ano + mes // 12, mes % 12 + 1, 1) - timedelta(days=1)).day
    return date(ano, mes, min(d.day, fim_do_mes)).isoformat()


def _dia_do_mes(texto, padrao):
    dia = _dia_local(texto)
    return int(dia[8:10]) if dia and len(dia) >= 10 else padrao


def _titulo(t):
    comerciante = t.get("merchant") or {}
    titulo = comerciante.get("name") or comerciante.get("businessName") or t.get("description") or "Transação do banco"
    parcela = (t.get("creditCardMetadata") or {})
    if parcela.get("installmentNumber") and parcela.get("totalInstallments"):
        titulo += f" ({parcela['installmentNumber']}/{parcela['totalInstallments']})"
    return " ".join(str(titulo).split())[:120]


def _data_transacao(t):
    """Compra parcelada: a Pluggy manda a data da compra em todas as parcelas.
    Aqui cada parcela vai para o mês em que cai (parcela 3 = data da compra + 2 meses)."""
    dia = _dia_local(t.get("date"))
    parcela = t.get("creditCardMetadata") or {}
    numero = parcela.get("installmentNumber")
    if isinstance(numero, int) and numero > 1:
        base = _dia_local(parcela.get("purchaseDate")) or dia
        return _somar_meses(base, numero - 1)
    return dia


def _numero(valor):
    try:
        return round(float(valor), 2)
    except (TypeError, ValueError):
        return 0.0


# ------------------------------------------------------------------ coleta
def coletar(desde):
    """Busca tudo de todos os Items e devolve:

    {"contas": [...], "cartoes": [...], "transacoes": [...], "avisos": [...]}

    Contas e cartões trazem saldo/limite como o banco informa. Transações trazem
    'origem' ("conta" ou "cartao"), 'externoOrigem' (id da conta/cartão na Pluggy),
    'tipo' (income/expense), 'valor' sempre positivo e a categoria da Pluggy.
    """
    config = ler_config()
    if config is None:
        raise ErroPluggy("A sincronização ainda não foi configurada: crie dados/pluggy.json (veja o README).")
    cliente = Cliente(config)
    saida = {"contas": [], "cartoes": [], "transacoes": [], "avisos": []}

    for item_id in config["itemIds"]:
        item = cliente.item(item_id)
        banco = ((item.get("connector") or {}).get("name") or "Banco").strip()
        status = item.get("status")
        if status in ("LOGIN_ERROR", "OUTDATED", "WAITING_USER_INPUT"):
            saida["avisos"].append(f"{banco}: a conexão precisa ser renovada em meu.pluggy.ai "
                                   f"(os dados podem estar desatualizados).")

        for conta in cliente.contas(item_id):
            nome = (conta.get("marketingName") or conta.get("name") or "").strip()
            nome = f"{banco} · {nome}" if nome and nome.lower() != banco.lower() else banco
            if conta.get("type") == "CREDIT":
                credito = conta.get("creditData") or {}
                limite = max(0.0, _numero(credito.get("creditLimit")))
                disponivel = credito.get("availableCreditLimit")
                usado = limite - _numero(disponivel) if disponivel is not None and limite else _numero(conta.get("balance"))
                saida["cartoes"].append({
                    "externoId": conta["id"], "nome": nome[:120],
                    "limiteTotal": limite, "limiteUsado": max(0.0, round(usado, 2)),
                    "fechamento": _dia_do_mes(credito.get("balanceCloseDate"), 10),
                    "vencimento": _dia_do_mes(credito.get("balanceDueDate"), 20),
                })
                origem = "cartao"
            else:
                saida["contas"].append({"externoId": conta["id"], "nome": nome[:120], "saldo": _numero(conta.get("balance"))})
                origem = "conta"

            for t in cliente.transacoes(conta["id"], desde):
                if t.get("status") == "PENDING":
                    continue  # ainda pode mudar ou sumir; entra quando for confirmada
                valor = _numero(t.get("amount"))
                # Conta: negativo = saiu dinheiro. Cartão: positivo = compra, negativo = pagamento/estorno.
                if origem == "cartao":
                    if valor <= 0:
                        continue  # pagamento da fatura já aparece como saída na conta; estorno é ignorado
                    tipo = "expense"
                else:
                    if valor == 0:
                        continue
                    tipo = "expense" if valor < 0 else "income"
                saida["transacoes"].append({
                    "externoId": t["id"], "origem": origem, "externoOrigem": conta["id"],
                    "titulo": _titulo(t), "data": _data_transacao(t), "tipo": tipo, "valor": abs(valor),
                    "categoriaPluggy": t.get("category"), "categoriaPluggyId": t.get("categoryId"),
                })
    return saida
