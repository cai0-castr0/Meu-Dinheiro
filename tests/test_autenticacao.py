"""MODO=demo da API v2 (Fase 5B): login, token, isolamento entre usuários, visitantes,
limites de pedidos e CORS. Só dados sintéticos, num banco temporário (ou no PostgreSQL de
teste, com MD_TESTE_POSTGRES)."""
from datetime import timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text

from api import autenticacao as auth
from api.config import Config, ErroConfig
from api.main import criar_app, inicializar_banco
from api.modelos import Usuario

SEGREDO = "segredo-de-teste-" + "x" * 40
PAGES = "https://cai0-castr0.github.io"
TABELAS_DO_USUARIO = ("configuracao", "categorias", "contas", "cartoes", "metas", "transacoes", "aportes_meta", "pagamentos_fatura",
                      "compras_planejadas", "compras_rapidas", "sincronizacoes", "transacoes_ignoradas")


def _config(url, **extra):
    base = dict(url_banco=url, modo="demo", jwt_segredo=SEGREDO, cors_origens=(PAGES,),
                pedidos_por_minuto=10_000, entradas_por_minuto=1_000, visitantes_por_hora=1_000)
    return Config(**{**base, **extra})


@pytest.fixture
def novo_app(url_v2, pasta_banco):
    apps = []

    def fazer(**extra):
        config = _config(url_v2, **extra)
        inicializar_banco(config)
        app = criar_app(config)
        apps.append(app)
        return TestClient(app, base_url="http://localhost", raise_server_exceptions=False)
    yield fazer
    for app in apps:
        app.state.banco.fechar()


@pytest.fixture
def cliente(novo_app):
    with novo_app() as c:
        yield c


def _token(r):
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


def cadastrar(cliente, email="ana@exemplo.com", senha="senha-boa-123"):
    return _token(cliente.post("/api/auth/cadastro", json={"email": email, "senha": senha}))


def contar(cliente, usuario_id=None):
    """Linhas de cada tabela (de um usuário, ou de todos)."""
    with cliente.app.state.banco.transacao(escrita=False, usuario_id=None) as s:
        filtro = "" if usuario_id is None else f" WHERE usuario_id = {int(usuario_id)}"
        return {t: s.execute(text(f"SELECT COUNT(*) FROM {t}{filtro}")).scalar() for t in TABELAS_DO_USUARIO}


# ------------------------------------------------------------------ configuração
def test_modo_demo_exige_segredo_forte(url_v2):
    for segredo in ("", "curto", "troque-isto-por-um-segredo-aleatorio-bem-grande-mesmo"):
        with pytest.raises(ErroConfig, match="JWT_SEGREDO"):
            Config(url_banco=url_v2, modo="demo", jwt_segredo=segredo).validar()
    with pytest.raises(ErroConfig, match="MODO"):
        Config(url_banco=url_v2, modo="producao").validar()


def test_modo_local_nao_tem_login(api_vazia):
    """No uso pessoal nada muda: sem token, sem rotas de login."""
    if api_vazia.versao != "v2":
        pytest.skip("só a v2 tem MODO")
    assert api_vazia.pedir("GET", "/estado")[0] == 200
    assert api_vazia.pedir("POST", "/auth/visitante")[0] == 404
    assert api_vazia.pedir("POST", "/auth/entrar", {"email": "a@b.com", "senha": "12345678"})[0] == 404


# ------------------------------------------------------------------------ login
def test_sem_token_pede_para_entrar(cliente):
    r = cliente.get("/api/estado")
    assert r.status_code == 401 and r.json()["precisaEntrar"] is True
    assert r.headers["www-authenticate"] == "Bearer"
    assert cliente.post("/api/contas", json={"nome": "x", "saldo": 1}).status_code == 401


def test_cadastro_entrar_e_usar(cliente):
    cab = cadastrar(cliente)
    estado = cliente.get("/api/estado", headers=cab).json()
    assert estado["contas"] == [] and len(estado["categorias"]) >= 8  # começa vazio, com o orçamento montado
    assert estado["precisaMigrarLocalStorage"] is False
    assert cliente.post("/api/contas", json={"nome": "Corrente", "saldo": 100}, headers=cab).status_code == 200
    cab2 = _token(cliente.post("/api/auth/entrar", json={"email": "ANA@exemplo.com ", "senha": "senha-boa-123"}))
    assert [c["nome"] for c in cliente.get("/api/estado", headers=cab2).json()["contas"]] == ["Corrente"]
    eu = cliente.get("/api/auth/eu", headers=cab2).json()
    assert eu == {"email": "ana@exemplo.com", "visitante": False, "expiraEm": None}


def test_senha_guardada_com_argon2(cliente):
    cadastrar(cliente, senha="minha-senha-secreta")
    with cliente.app.state.banco.transacao(escrita=False, usuario_id=None) as s:
        guardado = s.scalar(select(Usuario.senha_hash).where(Usuario.email == "ana@exemplo.com"))
    assert guardado.startswith("$argon2id$") and "minha-senha-secreta" not in guardado


@pytest.mark.parametrize("dados, status, trecho", [
    ({"email": "ana@exemplo.com", "senha": "curta"}, 400, "de 8 a 128"),
    ({"email": "sem-arroba", "senha": "senha-boa-123"}, 400, "email válido"),
    ({"email": "a@b", "senha": "senha-boa-123"}, 400, "email válido"),
    ({"email": 123, "senha": "senha-boa-123"}, 400, "email válido"),
    ({"email": "ana@exemplo.com"}, 400, "Informe a senha"),
    ({"email": "ana@exemplo.com", "senha": "x" * 129}, 400, "de 8 a 128"),
])
def test_cadastro_recusa_dados_ruins(cliente, dados, status, trecho):
    r = cliente.post("/api/auth/cadastro", json=dados)
    assert r.status_code == status and trecho in r.json()["erro"]


def test_email_repetido(cliente):
    cadastrar(cliente)
    r = cliente.post("/api/auth/cadastro", json={"email": "Ana@Exemplo.com", "senha": "outra-senha-123"})
    assert r.status_code == 409


def test_senha_errada_e_email_inexistente_dao_a_mesma_resposta(cliente):
    cadastrar(cliente)
    a = cliente.post("/api/auth/entrar", json={"email": "ana@exemplo.com", "senha": "senha-errada"})
    b = cliente.post("/api/auth/entrar", json={"email": "ninguem@exemplo.com", "senha": "senha-errada"})
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json() == {"erro": "Email ou senha incorretos.", "precisaEntrar": True}


# ------------------------------------------------------------------------- token
def _assinar(dados, segredo=SEGREDO, algoritmo="HS256"):
    return {"Authorization": "Bearer " + jwt.encode(dados, segredo, algorithm=algoritmo)}


def test_token_vencido_falso_ou_malformado(cliente):
    cadastrar(cliente)
    with cliente.app.state.banco.transacao(escrita=False, usuario_id=None) as s:
        uid = s.scalar(select(Usuario.id).where(Usuario.email == "ana@exemplo.com"))
    agora = int(auth.agora().timestamp())
    vencido = cliente.get("/api/estado", headers=_assinar({"sub": str(uid), "exp": agora - 10}))
    assert vencido.status_code == 401 and "expirou" in vencido.json()["erro"]
    ok = cliente.get("/api/estado", headers=_assinar({"sub": str(uid), "exp": agora + 600}))
    assert ok.status_code == 200
    for cab in (_assinar({"sub": str(uid), "exp": agora + 600}, segredo="outro-segredo-" + "y" * 40),  # assinatura errada
                _assinar({"sub": str(uid)}),                                                      # sem validade
                {"Authorization": "Bearer " + jwt.encode({"sub": str(uid), "exp": agora + 600}, None, algorithm="none")},
                {"Authorization": "Bearer abc.def.ghi"}, {"Authorization": "Basic YTpi"},
                _assinar({"sub": "1", "exp": agora + 600}),                                      # o usuário local não entra
                _assinar({"sub": "999999", "exp": agora + 600})):                                 # usuário que não existe
        r = cliente.get("/api/estado", headers=cab)
        assert r.status_code == 401, cab


def test_token_expira_no_tempo_configurado(novo_app):
    """Token emitido há 6 minutos com JWT_MINUTOS=5 já não vale; o de 4 minutos ainda vale."""
    with novo_app(jwt_minutos=5) as c:
        cadastrar(c)
        config = c.app.state.config
        with c.app.state.banco.transacao(escrita=False, usuario_id=None) as s:
            usuario = s.scalar(select(Usuario).where(Usuario.email == "ana@exemplo.com"))
        velho = auth.emitir_token(config, usuario, momento=auth.agora() - timedelta(minutes=6))
        recente = auth.emitir_token(config, usuario, momento=auth.agora() - timedelta(minutes=4))
        r = c.get("/api/estado", headers={"Authorization": "Bearer " + velho["token"]})
        assert r.status_code == 401 and "expirou" in r.json()["erro"]
        assert c.get("/api/estado", headers={"Authorization": "Bearer " + recente["token"]}).status_code == 200


# ------------------------------------------------------------------- isolamento
def test_um_usuario_nao_ve_nem_mexe_no_que_e_do_outro(cliente):
    ana, bia = cadastrar(cliente, "ana@exemplo.com"), cadastrar(cliente, "bia@exemplo.com")
    conta = cliente.post("/api/contas", json={"nome": "Conta da Ana", "saldo": 1000}, headers=ana).json()["id"]
    cartao = cliente.post("/api/cartoes", json={"nome": "Cartão da Ana", "limiteTotal": 500, "limiteUsado": 80}, headers=ana).json()["id"]
    pagamento = cliente.post(f"/api/cartoes/{cartao}/pagamentos", json={"valor": 30, "contaId": conta}, headers=ana).json()["id"]
    tx = cliente.post("/api/transacoes", json={"titulo": "Feira", "valor": 50, "data": "2026-12-01", "categoria": "alimentacao",
                                               "tipo": "expense", "origemTipo": "conta", "origemId": conta}, headers=ana).json()["id"]
    meta = cliente.post("/api/metas", json={"titulo": "Viagem", "valorAlvo": 300}, headers=ana).json()["id"]
    cliente.post(f"/api/metas/{meta}/aportes", json={"valor": 100, "contaId": conta}, headers=ana)
    plan = cliente.post("/api/compras-planejadas", json={"nome": "Cadeira"}, headers=ana).json()["id"]
    rap = cliente.post("/api/compras-rapidas", json={"nome": "Leite"}, headers=ana).json()["id"]
    cliente.put("/api/categorias/alimentacao", json={"limiteMensal": 777}, headers=ana)
    antes = cliente.get("/api/estado", headers=ana).json()

    visto = cliente.get("/api/estado", headers=bia).json()
    assert visto["contas"] == visto["cartoes"] == visto["transacoes"] == visto["metas"] == []
    assert visto["comprasPlanejadas"] == visto["comprasRapidas"] == []
    assert next(c for c in visto["categorias"] if c["key"] == "alimentacao")["limiteMensal"] != 777

    tentativas = [
        ("PUT", f"/api/contas/{conta}", {"nome": "Roubada", "saldo": 0}), ("DELETE", f"/api/contas/{conta}", None),
        ("PUT", f"/api/cartoes/{cartao}", {"nome": "x", "limiteTotal": 1}), ("DELETE", f"/api/cartoes/{cartao}", None),
        ("PUT", f"/api/transacoes/{tx}", {"titulo": "x", "valor": 1, "data": "2026-12-01", "categoria": "alimentacao",
                                          "tipo": "expense", "origemTipo": "conta", "origemId": conta}),
        ("DELETE", f"/api/transacoes/{tx}", None),
        ("PUT", f"/api/metas/{meta}", {"titulo": "x", "valorAlvo": 999}), ("DELETE", f"/api/metas/{meta}", {"confirmar": True}),
        ("POST", f"/api/metas/{meta}/aportes", {"valor": 1, "contaId": conta}),
        ("PUT", f"/api/compras-planejadas/{plan}", {"nome": "x"}), ("POST", f"/api/compras-planejadas/{plan}/alternar", None),
        ("DELETE", f"/api/compras-planejadas/{plan}", None),
        ("PUT", f"/api/compras-rapidas/{rap}", {"marcado": True, "valorReal": 5}), ("DELETE", f"/api/compras-rapidas/{rap}", None),
    ]
    for metodo, caminho, corpo in tentativas:
        r = cliente.request(metodo, caminho, json=corpo, headers=bia)
        assert r.status_code == 404, (metodo, caminho, r.status_code, r.text)
    # lançar na conta da outra pessoa, ou aportar dela, também não
    conta_bia = cliente.post("/api/contas", json={"nome": "Conta da Bia", "saldo": 10}, headers=bia).json()["id"]
    r = cliente.post("/api/transacoes", json={"titulo": "x", "valor": 1, "data": "2026-12-01", "categoria": "alimentacao",
                                              "tipo": "expense", "origemTipo": "conta", "origemId": conta}, headers=bia)
    assert r.status_code == 400 and "não existe" in r.json()["erro"]
    meta_bia = cliente.post("/api/metas", json={"titulo": "Minha", "valorAlvo": 300}, headers=bia).json()["id"]
    assert cliente.post(f"/api/metas/{meta_bia}/aportes", json={"valor": 1, "contaId": conta}, headers=bia).status_code == 404
    assert cliente.post(f"/api/metas/{meta}/aportes", json={"valor": 1, "contaId": conta_bia}, headers=bia).status_code == 404
    # pagamento de fatura: nem no cartão da Ana, nem com a conta da Ana, nem desfazer o dela
    assert cliente.post(f"/api/cartoes/{cartao}/pagamentos", json={"valor": 1, "contaId": conta_bia}, headers=bia).status_code == 404
    cartao_bia = cliente.post("/api/cartoes", json={"nome": "B", "limiteTotal": 100, "limiteUsado": 50}, headers=bia).json()["id"]
    assert cliente.post(f"/api/cartoes/{cartao_bia}/pagamentos", json={"valor": 1, "contaId": conta}, headers=bia).status_code == 404
    assert cliente.delete(f"/api/cartoes/{cartao}/pagamentos/{pagamento}", headers=bia).status_code == 404
    assert cliente.delete(f"/api/cartoes/{cartao_bia}/pagamentos/{pagamento}", headers=bia).status_code == 404
    # a lista rápida da Ana não entra no total da Bia
    cliente.put(f"/api/compras-rapidas/{rap}", json={"marcado": True, "valorReal": 5}, headers=ana)
    r = cliente.post("/api/compras-rapidas/finalizar", json={"origemTipo": "conta", "origemId": conta_bia, "categoria": "alimentacao"},
                     headers=bia)
    assert r.status_code == 400 and r.json()["erro"] == "Nenhum valor informado."

    depois = cliente.get("/api/estado", headers=ana).json()
    assert {k: v for k, v in depois.items() if k != "comprasRapidas"} == {k: v for k, v in antes.items() if k != "comprasRapidas"}


def test_mesma_sincronizacao_em_dois_usuarios(cliente):
    """O externo_id é único por usuário: o Banco Exemplo entra uma vez para cada um."""
    ana, bia = cadastrar(cliente, "ana@exemplo.com"), cadastrar(cliente, "bia@exemplo.com")
    a = cliente.post("/api/sincronizar", headers=ana).json()
    b = cliente.post("/api/sincronizar", headers=bia).json()
    assert a["novas"] == b["novas"] > 0
    assert cliente.post("/api/sincronizar", headers=ana).json()["novas"] == 0
    # apagar uma transação do banco na Ana não faz ela sumir da Bia
    tx = cliente.get("/api/estado", headers=ana).json()["transacoes"][0]["id"]
    cliente.delete(f"/api/transacoes/{tx}", headers=ana)
    assert len(cliente.get("/api/estado", headers=bia).json()["transacoes"]) == b["novas"]


def test_demo_nunca_chama_a_pluggy(cliente, monkeypatch):
    from backend import pluggy

    def proibido(*a, **k):
        raise AssertionError("a demo chamou a Pluggy")
    monkeypatch.setattr(pluggy, "coletar", proibido)
    cab = cadastrar(cliente)
    r = cliente.post("/api/sincronizar", headers=cab)
    assert r.status_code == 200 and r.json()["contas"] == 1
    assert cliente.get("/api/estado", headers=cab).json()["sincronizacao"]["configurada"] is True


def test_migracao_do_navegador_antigo_fica_fora_da_demo(cliente):
    cab = cadastrar(cliente)
    r = cliente.post("/api/migracao/localstorage", json={"contas": [{"id": 1, "nome": "x", "saldo": 1}]}, headers=cab)
    assert r.status_code == 404


# --------------------------------------------------------------------- visitantes
def test_visitante_entra_com_dados_de_exemplo_do_mes_atual(cliente):
    r = cliente.post("/api/auth/visitante")
    cab = _token(r)
    assert r.json()["usuario"]["visitante"] is True and r.json()["usuario"]["email"] is None
    estado = cliente.get("/api/estado", headers=cab).json()
    assert len(estado["transacoes"]) > 400 and len(estado["contas"]) == 3
    hoje = auth.agora().date().isoformat()
    datas = sorted(t["data"] for t in estado["transacoes"])
    assert datas[-1] <= hoje and datas[-1][:7] == hoje[:7] or int(hoje[8:]) <= 3
    for m in estado["metas"]:
        assert m["valorAtual"] == pytest.approx(sum(a["valor"] for a in m["aportes"]))
    # saldo = inicial + efeito das transações, aportes e faturas pagas (o deslocamento das datas não quebrou nada)
    for c in estado["contas"]:
        efeito = sum((t["valor"] if t["tipo"] == "income" else -t["valor"]) for t in estado["transacoes"]
                     if t["origemTipo"] == "conta" and t["origemId"] == c["id"])
        assert c["saldo"] == pytest.approx(c["saldoInicial"] + efeito - _saiu_da_conta(cliente, c["id"]), abs=0.001)
    # dois visitantes não se misturam
    outro = _token(cliente.post("/api/auth/visitante"))
    cliente.post("/api/contas", json={"nome": "Só do outro", "saldo": 1}, headers=outro)
    assert "Só do outro" not in [c["nome"] for c in cliente.get("/api/estado", headers=cab).json()["contas"]]


def _saiu_da_conta(cliente, conta_id):
    with cliente.app.state.banco.transacao(escrita=False, usuario_id=None) as s:
        return int(s.execute(text("SELECT COALESCE(SUM(valor_centavos), 0) FROM (SELECT conta_id, valor_centavos FROM aportes_meta "
                               "UNION ALL SELECT conta_id, valor_centavos FROM pagamentos_fatura) AS saidas WHERE conta_id = :c"),
                          {"c": conta_id}).scalar()) / 100  # int(): no PostgreSQL a soma vem como Decimal


def test_visitante_expira_em_24h_e_a_limpeza_apaga_tudo(cliente, monkeypatch):
    r = cliente.post("/api/auth/visitante")
    cab = _token(r)
    with cliente.app.state.banco.transacao(escrita=False, usuario_id=None) as s:
        vis = s.scalar(select(Usuario).where(Usuario.visitante.is_(True)))
        uid, expira, criado = vis.id, vis.expira_em, vis.criado_em
    assert expira - criado == timedelta(hours=24)
    assert sum(contar(cliente, uid).values()) > 500
    conta = cadastrar(cliente, "fica@exemplo.com")  # quem tem conta não é apagado pela limpeza
    cliente.post("/api/contas", json={"nome": "Minha", "saldo": 1}, headers=conta)
    local = contar(cliente, 1)

    assert cliente.app.state.limpar_visitantes() == 0  # ainda vale
    monkeypatch.setattr(auth, "agora", lambda: expira + timedelta(seconds=1))
    r = cliente.get("/api/estado", headers=cab)
    assert r.status_code == 401 and "visitante acabou" in r.json()["erro"]  # vencido já não entra, mesmo antes da limpeza
    assert cliente.app.state.limpar_visitantes() == 1
    assert sum(contar(cliente, uid).values()) == 0  # nada do visitante sobrou em nenhuma tabela
    with cliente.app.state.banco.transacao(escrita=False, usuario_id=None) as s:
        assert s.get(Usuario, uid) is None
    assert contar(cliente, 1) == local
    assert [c["nome"] for c in cliente.get("/api/estado", headers=conta).json()["contas"]] == ["Minha"]


def test_limite_de_visitantes_ativos(novo_app):
    with novo_app(limite_visitantes=2) as c:
        assert c.post("/api/auth/visitante").status_code == 200
        assert c.post("/api/auth/visitante").status_code == 200
        r = c.post("/api/auth/visitante")
        assert r.status_code == 503 and "Muitos visitantes" in r.json()["erro"]


# ------------------------------------------------------------- limites e CORS
def test_limite_de_tentativas_de_entrar(novo_app):
    with novo_app(entradas_por_minuto=3) as c:
        for _ in range(3):
            assert c.post("/api/auth/entrar", json={"email": "a@exemplo.com", "senha": "errada-123"}).status_code == 401
        r = c.post("/api/auth/entrar", json={"email": "a@exemplo.com", "senha": "errada-123"})
        assert r.status_code == 429 and int(r.headers["retry-after"]) >= 1


def test_limite_geral_de_pedidos(novo_app):
    with novo_app(pedidos_por_minuto=5) as c:
        codigos = [c.get("/api/estado").status_code for _ in range(7)]
        assert codigos[:5] == [401] * 5 and codigos[5:] == [429, 429]
        assert c.get("/").status_code == 200  # o site não conta


def test_limite_de_visitantes_por_ip(novo_app):
    with novo_app(visitantes_por_hora=1) as c:
        assert c.post("/api/auth/visitante").status_code == 200
        assert c.post("/api/auth/visitante").status_code == 429


def test_cors_so_para_o_site_do_pages(cliente):
    pre = cliente.options("/api/auth/visitante", headers={"Origin": PAGES, "Access-Control-Request-Method": "POST",
                                                           "Access-Control-Request-Headers": "content-type"})
    assert pre.status_code == 200 and pre.headers["access-control-allow-origin"] == PAGES
    r = cliente.post("/api/auth/visitante", headers={"Origin": PAGES})
    assert r.status_code == 200 and r.headers["access-control-allow-origin"] == PAGES
    estranho = "https://site-malicioso.example"
    pre = cliente.options("/api/auth/visitante", headers={"Origin": estranho, "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in pre.headers
    assert cliente.post("/api/auth/visitante", headers={"Origin": estranho}).status_code == 403


def test_cabecalhos_de_seguranca_na_demo(cliente):
    r = cliente.post("/api/auth/visitante")
    for nome, valor in (("x-content-type-options", "nosniff"), ("x-frame-options", "DENY"), ("cache-control", "no-store")):
        assert r.headers[nome] == valor


def test_corpo_grande_recusado_antes_do_login(cliente):
    r = cliente.post("/api/auth/entrar", content=b"{" + b" " * 1_100_000 + b"}", headers={"Content-Type": "application/json"})
    assert r.status_code == 413


def test_usuarios_no_banco(cliente):
    cadastrar(cliente)
    cliente.post("/api/auth/visitante")
    with cliente.app.state.banco.transacao(escrita=False, usuario_id=None) as s:
        assert s.scalar(select(func.count()).select_from(Usuario)) == 3  # local + conta + visitante
