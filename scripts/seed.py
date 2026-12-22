"""Gera um banco do Meu Dinheiro com dados fictícios e coerentes.

Serve para testes, para a demonstração e, mais tarde, para a camada analítica.
Nunca grava dentro de dados/ (onde fica o banco pessoal de verdade).

    py scripts/seed.py --saida /tmp/demo.db
    py scripts/seed.py --saida /tmp/demo.db --semente 7 --anos 2 --hoje 2026-12-21 --json /tmp/demo.json

Com a mesma semente e a mesma data de "hoje" o resultado é sempre idêntico.

Coerência garantida:
- o saldo de cada conta é o saldo inicial + receitas - despesas - aportes - faturas
  de cartão pagas, e nunca fica negativo em nenhum momento da história;
- o valor guardado de cada meta é a soma dos aportes;
- o limite usado de cada cartão é a soma das compras ainda não pagas (a fatura é paga
  no vencimento) e nunca passa do limite total;
- só há transações até a data de "hoje".
"""
import argparse
import calendar
import json
import random
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
for _caminho in (RAIZ, RAIZ / "scripts"):
    if str(_caminho) not in sys.path:
        sys.path.insert(0, str(_caminho))

from faker import Faker  # noqa: E402

from backend import banco  # noqa: E402

PASTA_DADOS_REAIS = (RAIZ / "dados").resolve()

TABELAS = ("configuracao", "contas", "cartoes", "categorias", "transacoes", "metas", "aportes_meta", "pagamentos_fatura",
           "compras_planejadas", "compras_rapidas")


class ErroSeed(Exception):
    pass


# ------------------------------------------------------------------ utilidades
def _dentro_de_dados(caminho):
    alvo = Path(caminho).resolve()
    return alvo == PASTA_DADOS_REAIS or PASTA_DADOS_REAIS in alvo.parents


def _dinheiro(rng, minimo, maximo):
    return round(rng.uniform(minimo, maximo), 2)


def _meses(inicio, fim):
    """Primeiro dia de cada mês entre inicio e fim (inclusive)."""
    atual = date(inicio.year, inicio.month, 1)
    while atual <= fim:
        yield atual
        atual = date(atual.year + (atual.month == 12), atual.month % 12 + 1, 1)


def _dia(mes, dia):
    return date(mes.year, mes.month, min(dia, calendar.monthrange(mes.year, mes.month)[1]))


# ------------------------------------------------------------------- esquema
def _criar_esquema(con):
    """Mesmo esquema do servidor (backend/esquema.sql) e as mesmas categorias dos dados iniciais."""
    for comando in banco._comandos((banco.PASTA_BACKEND / "esquema.sql").read_text(encoding="utf-8")):
        con.execute(comando)
    banco._migrar(con)
    for comando in banco._comandos((banco.PASTA_BACKEND / "dados_iniciais.sql").read_text(encoding="utf-8")):
        if comando.lstrip().upper().startswith("INSERT INTO CATEGORIAS"):
            con.execute(comando)
    banco.gravar_config(con, "versao_esquema", banco.VERSAO_ESQUEMA)
    # o painel não deve oferecer a migração do localStorage antigo num banco gerado
    banco.gravar_config(con, "migrado_localstorage", "nada")


# --------------------------------------------------------------- geração
class _Gerador:
    def __init__(self, con, semente, anos, hoje):
        self.con = con
        self.rng = random.Random(semente)
        self.fake = Faker("pt_BR")
        self.fake.seed_instance(semente)
        self.hoje = hoje
        self.inicio = date(hoje.year - anos, hoje.month, 1)
        self.saldos = {}
        self.saldos_iniciais = {}
        self.faturas_pagas = {}
        self.cartoes = {}
        self.total_transacoes = 0

    # ---------------------------------------------------------- cadastros
    def contas(self):
        nomes = ["Banco Aurora (corrente)", "Banco Horizonte (poupança)", "Carteira"]
        faixas = [(1500, 4000), (2000, 6000), (100, 400)]
        for nome, (a, b) in zip(nomes, faixas, strict=True):
            inicial = _dinheiro(self.rng, a, b)
            id_ = self.con.execute("INSERT INTO contas (nome, saldo) VALUES (?, 0)", (nome,)).lastrowid
            self.saldos[id_] = inicial
            self.saldos_iniciais[id_] = inicial
            self.faturas_pagas[id_] = 0.0
        self.corrente, self.poupanca, self.carteira = sorted(self.saldos)

    def cartoes_de_credito(self):
        for nome, faixa in (("Cartão Aurora Platinum", (5000, 9000)), ("Cartão Horizonte", (2000, 4000))):
            limite = round(self.rng.randrange(faixa[0], faixa[1], 500), 2)
            fechamento = self.rng.choice([3, 5, 8, 12, 15])
            vencimento = min(28, fechamento + 8)
            id_ = self.con.execute(
                "INSERT INTO cartoes (nome, limite_total, limite_usado, fechamento, vencimento) VALUES (?, ?, 0, ?, ?)",
                (nome, limite, fechamento, vencimento)).lastrowid
            self.cartoes[id_] = {"limite": limite, "fechamento": fechamento, "vencimento": vencimento,
                                 "usado": 0.0, "pendentes": []}

    # ---------------------------------------------------------- lançamentos
    def _inserir(self, titulo, dia, categoria, tipo, valor, conta_id=None, cartao_id=None):
        self.con.execute(
            "INSERT INTO transacoes (titulo, data, categoria, tipo, valor, conta_id, cartao_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (titulo, dia.isoformat(), categoria, tipo, valor, conta_id, cartao_id))
        self.total_transacoes += 1

    def _cabe(self, valor):
        """Ninguém gasta o que não tem: o dinheiro das contas sempre cobre as faturas em aberto.
        Assim a fatura sempre pode ser paga no vencimento e nenhum saldo fica negativo."""
        em_aberto = sum(c["usado"] for c in self.cartoes.values())
        return sum(self.saldos.values()) - em_aberto - valor >= 0

    def receita(self, titulo, dia, categoria, valor, conta_id):
        self.saldos[conta_id] = round(self.saldos[conta_id] + valor, 2)
        self._inserir(titulo, dia, categoria, "income", valor, conta_id=conta_id)

    def rendimento(self, dia):
        """Rendimento mensal da poupança (0,6% ao mês)."""
        valor = round(self.saldos[self.poupanca] * 0.006, 2)
        if valor >= 0.01:
            self.receita("Rendimento da poupança", dia, "outros_r", valor, self.poupanca)

    def despesa_conta(self, titulo, dia, categoria, valor, preferida=None):
        """Sai da conta preferida; se não houver saldo, de outra que tenha. Sem dinheiro, a despesa não acontece."""
        if not self._cabe(valor):
            return False
        ordem = [preferida or self.corrente] + [c for c in (self.corrente, self.carteira, self.poupanca) if c != preferida]
        for conta_id in ordem:
            if self.saldos[conta_id] >= valor:
                self.saldos[conta_id] = round(self.saldos[conta_id] - valor, 2)
                self._inserir(titulo, dia, categoria, "expense", valor, conta_id=conta_id)
                return True
        return False

    def despesa_cartao(self, titulo, dia, categoria, valor):
        cartao_id = self.rng.choice(sorted(self.cartoes))
        c = self.cartoes[cartao_id]
        if not self._cabe(valor):
            return False
        if c["usado"] + valor > c["limite"]:
            return self.despesa_conta(titulo, dia, categoria, valor)
        c["usado"] = round(c["usado"] + valor, 2)
        c["pendentes"].append((dia, valor))
        self._inserir(titulo, dia, categoria, "expense", valor, cartao_id=cartao_id)
        return True

    def pagar_fatura(self, cartao_id, dia):
        """No vencimento, paga as compras até o último fechamento. Se a corrente não cobre, completa
        com outra conta (um pagamento por conta)."""
        c = self.cartoes[cartao_id]
        fechamento = _dia(dia, c["fechamento"])
        total = round(sum(v for d, v in c["pendentes"] if d <= fechamento), 2)
        if total <= 0:
            return
        c["pendentes"] = [(d, v) for d, v in c["pendentes"] if d > fechamento]
        c["usado"] = round(c["usado"] - total, 2)
        restante = total
        for conta_id in (self.corrente, self.poupanca, self.carteira):
            parte = round(min(restante, self.saldos[conta_id]), 2)
            if parte > 0:
                self.saldos[conta_id] = round(self.saldos[conta_id] - parte, 2)
                self.faturas_pagas[conta_id] = round(self.faturas_pagas[conta_id] + parte, 2)
                restante = round(restante - parte, 2)
                self.con.execute("INSERT INTO pagamentos_fatura (cartao_id, conta_id, data, valor) VALUES (?, ?, ?, ?)",
                                 (cartao_id, conta_id, dia.isoformat(), parte))
        if restante > 0:
            raise ErroSeed("Simulação sem dinheiro para pagar a fatura: ajuste as faixas de renda e gasto.")

    def despesa(self, titulo, dia, categoria, valor, no_cartao=0.5):
        if self.rng.random() < no_cartao:
            return self.despesa_cartao(titulo, dia, categoria, valor)
        return self.despesa_conta(titulo, dia, categoria, valor)

    # ---------------------------------------------------------- um mês da vida
    def mes(self, mes, salario, metas):
        eventos = []  # (dia, ordem, função)
        r = self.rng

        eventos.append((5, 0, lambda d: self.receita("Salário", d, "salario", salario, self.corrente)))
        if mes.month == 12:
            eventos.append((20, 0, lambda d: self.receita("13º salário", d, "salario", salario, self.corrente)))
        eventos.append((1, 0, lambda d: self.rendimento(d)))
        if r.random() < 0.35:
            valor = _dinheiro(r, 300, 1500)
            titulo = "Freelance: " + self.fake.company()
            eventos.append((r.randint(8, 25), 0, lambda d, v=valor, t=titulo: self.receita(t, d, "freelance", v, self.corrente)))
        if r.random() < 0.1:
            valor = _dinheiro(r, 50, 400)
            eventos.append((r.randint(1, 28), 0, lambda d, v=valor: self.receita("Venda de usado", d, "outros_r", v, self.carteira)))

        eventos.append((10, 1, lambda d, v=self.aluguel: self.despesa_conta("Aluguel", d, "moradia", v)))
        for titulo, (a, b) in (("Conta de luz", (120, 260)), ("Internet", (99.9, 99.9)), ("Conta de água", (60, 130))):
            valor = _dinheiro(r, a, b)
            eventos.append((r.randint(12, 20), 1, lambda d, t=titulo, v=valor: self.despesa_conta(t, d, "moradia", v)))
        eventos.append((15, 1, lambda d: self.despesa_cartao("Curso online", d, "educacao", 149.9)))

        for semana in range(4):
            valor = _dinheiro(r, 120, 380)
            mercado = r.choice(["Supermercado", "Mercado do bairro", "Hortifruti", "Atacadão"])
            eventos.append((1 + semana * 7 + r.randint(0, 5), 2,
                            lambda d, t=mercado, v=valor: self.despesa(t, d, "alimentacao", v, 0.7)))
        for _ in range(r.randint(2, 5)):
            valor = _dinheiro(r, 35, 160)
            titulo = "Restaurante " + self.fake.last_name()
            eventos.append((r.randint(1, 28), 2, lambda d, t=titulo, v=valor: self.despesa(t, d, "alimentacao", v, 0.8)))
        for _ in range(r.randint(3, 8)):
            valor = _dinheiro(r, 12, 45)
            eventos.append((r.randint(1, 28), 2, lambda d, v=valor: self.despesa("Transporte por app", d, "transporte", v, 0.9)))
        valor = _dinheiro(r, 150, 260)
        eventos.append((r.randint(1, 28), 2, lambda d, v=valor: self.despesa("Combustível", d, "transporte", v, 0.5)))
        for _ in range(r.randint(0, 3)):
            valor = _dinheiro(r, 40, 220)
            titulo = r.choice(["Cinema", "Show", "Streaming", "Bar com amigos", "Passeio no parque"])
            eventos.append((r.randint(1, 28), 2, lambda d, t=titulo, v=valor: self.despesa(t, d, "lazer", v, 0.8)))
        if r.random() < 0.45:
            valor = _dinheiro(r, 30, 320)
            titulo = r.choice(["Farmácia", "Consulta médica", "Exame de rotina"])
            eventos.append((r.randint(1, 28), 2, lambda d, t=titulo, v=valor: self.despesa(t, d, "saude", v, 0.5)))
        if r.random() < 0.5:
            valor = _dinheiro(r, 60, 450)
            titulo = "Loja " + self.fake.last_name()
            eventos.append((r.randint(1, 28), 2, lambda d, t=titulo, v=valor: self.despesa(t, d, "compras", v, 0.9)))
        if r.random() < 0.2:
            valor = _dinheiro(r, 20, 150)
            eventos.append((r.randint(1, 28), 2, lambda d, v=valor: self.despesa("Presente", d, "outros", v, 0.6)))

        for cartao_id, c in self.cartoes.items():
            eventos.append((c["vencimento"], 1, lambda d, i=cartao_id: self.pagar_fatura(i, d)))
        for meta in metas:
            eventos.append((6, 3, lambda d, m=meta: self.aporte(m, d)))

        for dia, _, acao in sorted(eventos, key=lambda e: (e[0], e[1])):
            data = _dia(mes, dia)
            if self.inicio <= data <= self.hoje:
                acao(data)

    # ---------------------------------------------------------- metas
    def criar_metas(self):
        modelos = [
            ("Reserva de emergência", 15000, "outros", "Alta", 0.9, 450),
            ("Viagem de férias", 6000, "lazer", "Média", 0.6, 300),
            ("Notebook novo", 4500, "compras", "Baixa", 0.4, 250),
            ("Entrada do apartamento", 40000, "moradia", "Média", 0.8, 500),
        ]
        metas = []
        for titulo, alvo, categoria, prioridade, chance, aporte in modelos:
            limite = date(self.hoje.year + 1, self.rng.randint(1, 12), self.rng.randint(1, 28)).isoformat()
            id_ = self.con.execute(
                "INSERT INTO metas (titulo, valor_alvo, valor_atual, categoria, data_limite, prioridade) VALUES (?, ?, 0, ?, ?, ?)",
                (titulo, alvo, categoria, limite, prioridade)).lastrowid
            metas.append({"id": id_, "alvo": float(alvo), "atual": 0.0, "chance": chance, "aporte": aporte})
        return metas

    def reserva(self):
        """Dinheiro que fica na corrente para pagar as faturas e as contas do mês."""
        return 2500 + sum(c["usado"] for c in self.cartoes.values())

    def aporte(self, meta, dia):
        if self.rng.random() > meta["chance"]:
            return
        valor = round(min(meta["aporte"] * self.rng.uniform(0.6, 1.4), meta["alvo"] - meta["atual"]), 2)
        # da corrente, com o que sobra acima de uma reserva para as contas do mês; senão, da poupança
        if self.saldos[self.corrente] - valor >= self.reserva() and self._cabe(valor):
            conta = self.corrente
        elif self.saldos[self.poupanca] >= valor and self._cabe(valor):
            conta = self.poupanca
        else:
            return
        if valor <= 0:
            return
        self.saldos[conta] = round(self.saldos[conta] - valor, 2)
        meta["atual"] = round(meta["atual"] + valor, 2)
        self.con.execute("INSERT INTO aportes_meta (meta_id, conta_id, data, valor) VALUES (?, ?, ?, ?)",
                         (meta["id"], conta, dia.isoformat(), valor))

    # ---------------------------------------------------------- listas
    def listas(self):
        planejadas = [
            ("Cadeira de escritório", "compras", 900, "Alta"),
            ("Fone sem fio", "compras", 350, "Média"),
            ("Curso de inglês (semestre)", "educacao", 1200, "Média"),
            ("Bicicleta", "lazer", 1800, "Baixa"),
            ("Óculos novos", "saude", 650, "Alta"),
        ]
        for i, (nome, categoria, valor, prioridade) in enumerate(planejadas):
            desejada = (self.hoje + timedelta(days=self.rng.randint(10, 240))).isoformat() if i != 3 else None
            self.con.execute(
                "INSERT INTO compras_planejadas (nome, categoria, valor_estimado, data_desejada, prioridade, comprado) "
                "VALUES (?, ?, ?, ?, ?, ?)", (nome, categoria, float(valor), desejada, prioridade, 1 if i == 1 else 0))
        for nome, qtd, valor, marcado in (("Arroz 5 kg", 1, 27.9, 1), ("Café", 2, 38.5, 1), ("Leite", 6, None, 0),
                                          ("Frutas da semana", 1, None, 0)):
            self.con.execute("INSERT INTO compras_rapidas (nome, quantidade, valor_real, marcado) VALUES (?, ?, ?, ?)",
                             (nome, qtd, valor, marcado))

    # ---------------------------------------------------------- tudo
    def gerar(self):
        self.contas()
        self.cartoes_de_credito()
        metas = self.criar_metas()
        salario = _dinheiro(self.rng, 4300, 5000)
        self.aluguel = _dinheiro(self.rng, 1400, 1900)
        for mes in _meses(self.inicio, self.hoje):
            if mes.month == 1 and mes != self.inicio:  # reajuste anual
                salario = round(salario * 1.05, 2)
                self.aluguel = round(self.aluguel * 1.04, 2)
            self.mes(mes, salario, metas)
        for conta_id, saldo in self.saldos.items():
            self.con.execute("UPDATE contas SET saldo = ? WHERE id = ?", (saldo, conta_id))
        for cartao_id, c in self.cartoes.items():
            self.con.execute("UPDATE cartoes SET limite_usado = ? WHERE id = ?", (c["usado"], cartao_id))
        for m in metas:
            self.con.execute("UPDATE metas SET valor_atual = ? WHERE id = ?", (m["atual"], m["id"]))
        self.listas()
        return {
            "inicio": self.inicio.isoformat(),
            "hoje": self.hoje.isoformat(),
            "transacoes": self.total_transacoes,
            "saldos_iniciais": dict(self.saldos_iniciais),
            "saldos_finais": dict(self.saldos),
            "faturas_pagas": dict(self.faturas_pagas),
        }


# ------------------------------------------------------------------ API pública
def gerar(saida, semente=42, anos=3, hoje=None, forcar=False):
    """Cria o banco em `saida` e devolve um resumo (inclui os saldos iniciais, que o esquema atual não guarda)."""
    saida = Path(saida)
    if _dentro_de_dados(saida):
        raise ErroSeed("Recusado: o seed nunca grava dentro de dados/ (lá fica o banco pessoal de verdade).")
    if saida.exists():
        if not forcar:
            raise ErroSeed(f"{saida} já existe. Use --forcar para substituir.")
        saida.unlink()
    if not 1 <= anos <= 10:
        raise ErroSeed("--anos precisa estar entre 1 e 10.")
    saida.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(saida, isolation_level=None)
    con.row_factory = sqlite3.Row
    try:
        con.execute("PRAGMA foreign_keys = ON")
        con.execute("BEGIN")
        _criar_esquema(con)
        resumo = _Gerador(con, semente, anos, hoje or date.today()).gerar()
        con.execute("COMMIT")
    except BaseException:
        if con.in_transaction:
            con.execute("ROLLBACK")
        con.close()
        saida.unlink(missing_ok=True)
        raise
    con.close()
    return resumo


def exportar_json(banco_path, destino):
    """Copia as tabelas para um JSON (usado pela demonstração estática do front-end)."""
    if _dentro_de_dados(destino) or _dentro_de_dados(banco_path):
        raise ErroSeed("Recusado: nada de dados/ entra ou sai do seed.")
    con = sqlite3.connect(banco_path)
    con.row_factory = sqlite3.Row
    try:
        tabelas = {t: [dict(r) for r in con.execute(f"SELECT * FROM {t} ORDER BY rowid")] for t in TABELAS}
    finally:
        con.close()
    Path(destino).write_text(json.dumps(tabelas, ensure_ascii=False, indent=1), encoding="utf-8")
    return tabelas


def gerar_v2(saida, semente=42, anos=3, hoje=None, forcar=False):
    """Mesmos dados, no formato da API v2: gera na v1 (temporário) e converte com scripts/migrar_banco_v1.py."""
    import tempfile

    from migrar_banco_v1 import migrar
    saida = Path(saida)
    if _dentro_de_dados(saida):
        raise ErroSeed("Recusado: o seed nunca grava dentro de dados/ (lá fica o banco pessoal de verdade).")
    if saida.exists():
        if not forcar:
            raise ErroSeed(f"{saida} já existe. Use --forcar para substituir.")
        saida.unlink()
    with tempfile.TemporaryDirectory() as pasta:
        v1 = Path(pasta) / "v1.db"
        resumo = gerar(v1, semente, anos, hoje)
        migrar(v1, saida)
    return resumo


def main(argv=None):
    p = argparse.ArgumentParser(description="Gera um banco do Meu Dinheiro com dados fictícios.")
    p.add_argument("--saida", required=True, help="arquivo .db a criar (nunca dentro de dados/)")
    p.add_argument("--semente", type=int, default=42)
    p.add_argument("--anos", type=int, default=3)
    p.add_argument("--hoje", type=date.fromisoformat, default=None, help="AAAA-MM-DD (padrão: hoje)")
    p.add_argument("--json", help="também exporta as tabelas para este arquivo JSON")
    p.add_argument("--forcar", action="store_true", help="substitui o arquivo de saída se ele existir")
    p.add_argument("--v2", action="store_true", help="grava no formato da API v2 (py -m api --banco ...)")
    args = p.parse_args(argv)
    try:
        if args.v2:
            resumo = gerar_v2(args.saida, args.semente, args.anos, args.hoje, args.forcar)
        else:
            resumo = gerar(args.saida, args.semente, args.anos, args.hoje, args.forcar)
            if args.json:
                exportar_json(args.saida, args.json)
    except ErroSeed as e:
        print(e, file=sys.stderr)
        return 2
    print(f"{resumo['transacoes']} transações de {resumo['inicio']} a {resumo['hoje']} gravadas em {args.saida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
