"""App FastAPI da v2: rotas /api/* (mesmo contrato da v1), proteções HTTP e o site.

    py -m api            # http://localhost:8080 (Swagger em /docs)

Proteções (as mesmas da v1, itens 7, 19, 20 e 21 do relatório):
- Host precisa ser localhost/127.0.0.1 (421), Origin de outro site é recusado (403);
- corpo só JSON (415), até 1 MB (413); JSON quebrado, NaN e não-objeto dão 400;
- só index.html, css/ e js/ são servidos: nada de dados/, backend/, .git, listagem de pasta ou %00.

MODO=demo (Fase 5B, ver api/config.py): toda rota /api pede um token (Authorization:
Bearer ...) e só enxerga os dados do dono dele; /api/auth/* cria conta, entra e entra
como visitante; limite de pedidos por IP (api/limites.py), CORS só para CORS_ORIGENS,
sincronização com o "Banco Exemplo" (nunca com a Pluggy) e limpeza de visitantes vencidos.
"""
import asyncio
import logging
import mimetypes
from contextlib import asynccontextmanager

from fastapi import Body, Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import esquemas as e
from . import servicos as sv
from .config import RAIZ, Config
from .db import Banco
from .limites import LimitarPedidos
from .modelos import USUARIO_LOCAL, Usuario
from .seguranca import ProtecoesHttp

log = logging.getLogger("meu_dinheiro")
mimetypes.add_type("text/javascript", ".jsx")
mimetypes.add_type("text/javascript", ".js")

DESCRICAO = """API do **Meu Dinheiro**, painel de finanças pessoais.

Mesmo contrato da v1 (`backend/`): valores em reais na entrada e na saída, guardados
em centavos no banco. Erros sempre como `{"erro": "mensagem"}`.
"""


def _resposta_erro(status, mensagem):
    return JSONResponse({"erro": mensagem}, status_code=status)


def _mensagem_validacao(erros):
    """Primeiro erro do Pydantic em português (as regras de esquemas.py já trazem a mensagem)."""
    if not erros:
        return "Dados inválidos."
    primeiro = erros[0]
    if primeiro.get("type") == "negocio":
        return primeiro["msg"]
    if primeiro.get("type") == "json_invalid":
        return "O corpo do pedido não é um JSON válido."
    if primeiro.get("type") in ("model_attributes_type", "dict_type", "model_type") or primeiro.get("loc") == ("body",):
        return "O corpo do pedido precisa ser um objeto JSON."
    return "Dados inválidos."


def criar_app(config: Config | None = None) -> FastAPI:
    config = (config or Config.do_ambiente()).validar()
    banco = Banco(config.url_banco)

    def limpar():
        from .autenticacao import limpar_visitantes
        with banco.transacao(usuario_id=None) as s:
            apagados = limpar_visitantes(s)
        if apagados:
            log.info("Visitantes vencidos apagados: %d", apagados)
        return apagados

    async def limpeza_periodica():
        while True:
            try:
                await asyncio.to_thread(limpar)
            except Exception:  # noqa: BLE001 (a limpeza nunca derruba a API; tenta de novo na próxima volta)
                log.exception("Falha ao limpar visitantes")
            await asyncio.sleep(config.limpeza_minutos * 60)

    @asynccontextmanager
    async def ciclo(_app):
        tarefa = asyncio.create_task(limpeza_periodica()) if config.demo else None
        yield
        if tarefa:
            tarefa.cancel()
        banco.fechar()

    app = FastAPI(lifespan=ciclo, title="Meu Dinheiro API", version="2.0.0", description=DESCRICAO,
                  openapi_tags=[{"name": n} for n in ("estado", "contas", "cartões", "categorias", "transações", "metas",
                                                       "compras planejadas", "lista rápida", "migração", "sincronização",
                                                       "login")])
    app.state.config = config
    app.state.banco = banco
    app.state.limpar_visitantes = limpar
    app.add_middleware(ProtecoesHttp, hosts=config.hosts_permitidos, tamanho_maximo=config.tamanho_maximo,
                       origens=config.cors_origens if config.demo else ())
    if config.demo:  # add_middleware põe por fora: CORS responde o preflight, o limite vem antes das rotas
        app.add_middleware(LimitarPedidos, config=config)
        if config.cors_origens:
            app.add_middleware(CORSMiddleware, allow_origins=list(config.cors_origens), allow_credentials=False,
                               allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["Authorization", "Content-Type"],
                               max_age=600)

    from backend import pluggy
    from backend.sincronizacao import PULAR, categoria_local
    app.state.pluggy = pluggy

    def situacao(s):
        return sv.situacao_sincronizacao(s, (lambda: True) if config.demo else app.state.pluggy.configurada)

    # ----------------------------------------------------------- quem está pedindo
    portador = HTTPBearer(auto_error=False, description="Só no MODO=demo: o token de /api/auth/entrar ou /api/auth/visitante.")

    def usuario(credenciais: HTTPAuthorizationCredentials | None = Depends(portador)) -> int:
        """MODO=local: sempre o usuário local. MODO=demo: o dono do token (ou 401)."""
        if not config.demo:
            return USUARIO_LOCAL
        from .autenticacao import NaoAutenticado, usuario_do_token
        if credenciais is None:
            raise NaoAutenticado("Entre na sua conta ou como visitante para continuar.")
        with banco.transacao(escrita=False, usuario_id=None) as s:
            return usuario_do_token(s, config, credenciais.credentials).id

    # ----------------------------------------------------------- erros
    @app.exception_handler(sv.ErroDeNegocio)
    async def _negocio(request, exc):
        resposta = _resposta_erro(exc.status, exc.mensagem)
        if exc.status == 401:  # o front mostra a tela de entrar
            resposta = JSONResponse({"erro": exc.mensagem, "precisaEntrar": True}, status_code=401,
                                    headers={"WWW-Authenticate": "Bearer"})
        return resposta

    @app.exception_handler(RequestValidationError)
    async def _validacao(request, exc):
        return _resposta_erro(400, _mensagem_validacao(exc.errors()))

    @app.exception_handler(IntegrityError)
    async def _integridade(request, exc):
        log.warning("Banco recusou: %r", exc)
        return _resposta_erro(409, "O banco recusou a operação porque os dados não batem com os registros existentes.")

    @app.exception_handler(StarletteHTTPException)
    async def _http(request, exc):
        if exc.status_code == 404:
            return _resposta_erro(404, "Rota não encontrada." if request.url.path.startswith("/api/") else "Arquivo não encontrado.")
        if exc.status_code == 405:
            return _resposta_erro(405, "Método não permitido.")
        return _resposta_erro(exc.status_code, str(exc.detail))

    @app.exception_handler(Exception)
    async def _inesperado(request, exc):
        log.exception("Erro na API")
        return _resposta_erro(500, "Erro interno no servidor.")

    def gravar(u, funcao, *args):
        try:
            with banco.transacao(usuario_id=u) as s:
                return funcao(s, *args)
        except (KeyError, TypeError, ValueError) as erro:  # dado malformado (ex.: migração sem um campo)
            log.warning("Dados recusados: %r", erro)
            raise sv.ErroDeNegocio("Dados inválidos.") from erro

    def ler(u, funcao, *args):
        with banco.transacao(escrita=False, usuario_id=u) as s:
            return funcao(s, *args)

    def ok(resultado):
        return {"ok": True} if resultado is None else resultado

    # ----------------------------------------------------------- rotas
    @app.get("/api/estado", tags=["estado"], summary="Tudo o que o painel precisa")
    def estado(u: int = Depends(usuario)):
        return ler(u, sv.estado, situacao)

    @app.post("/api/contas", tags=["contas"])
    def criar_conta(d: e.ContaEntrada = Body(...), u: int = Depends(usuario)):
        return {"id": gravar(u, sv.salvar_conta, d)}

    @app.put("/api/contas/{id_}", tags=["contas"])
    def editar_conta(id_: int, d: e.ContaEntrada = Body(...), u: int = Depends(usuario)):
        return {"id": gravar(u, sv.salvar_conta, d, id_)}

    @app.delete("/api/contas/{id_}", tags=["contas"])
    def apagar_conta(id_: int, u: int = Depends(usuario)):
        return ok(gravar(u, sv.apagar_conta, id_))

    @app.post("/api/cartoes", tags=["cartões"])
    def criar_cartao(d: e.CartaoEntrada = Body(...), u: int = Depends(usuario)):
        return {"id": gravar(u, sv.salvar_cartao, d)}

    @app.put("/api/cartoes/{id_}", tags=["cartões"])
    def editar_cartao(id_: int, d: e.CartaoEntrada = Body(...), u: int = Depends(usuario)):
        return {"id": gravar(u, sv.salvar_cartao, d, id_)}

    @app.delete("/api/cartoes/{id_}", tags=["cartões"])
    def apagar_cartao(id_: int, u: int = Depends(usuario)):
        return ok(gravar(u, sv.apagar_cartao, id_))

    @app.post("/api/cartoes/{id_}/pagamentos", tags=["cartões"], summary="Paga a fatura: sai da conta e libera o limite")
    def pagar_fatura(id_: int, d: e.PagamentoEntrada = Body(...), u: int = Depends(usuario)):
        return {"id": gravar(u, sv.pagar_fatura, id_, d)}

    @app.delete("/api/cartoes/{id_}/pagamentos/{pagamento_id}", tags=["cartões"], summary="Desfaz um pagamento de fatura")
    def desfazer_pagamento(id_: int, pagamento_id: int, u: int = Depends(usuario)):
        return ok(gravar(u, sv.desfazer_pagamento, id_, pagamento_id))

    @app.put("/api/categorias/{chave}", tags=["categorias"], summary="Muda o limite mensal do orçamento")
    def limite_categoria(chave: str, d: e.LimiteCategoriaEntrada = Body(...), u: int = Depends(usuario)):
        return ok(gravar(u, sv.atualizar_limite_categoria, chave, d))

    @app.post("/api/transacoes", tags=["transações"])
    def criar_transacao(d: e.TransacaoEntrada = Body(...), u: int = Depends(usuario)):
        return {"id": gravar(u, sv.criar_transacao, d)}

    @app.put("/api/transacoes/{id_}", tags=["transações"])
    def editar_transacao(id_: int, d: e.TransacaoEntrada = Body(...), u: int = Depends(usuario)):
        return {"id": gravar(u, sv.atualizar_transacao, id_, d)}

    @app.delete("/api/transacoes/{id_}", tags=["transações"], summary="Apaga e estorna no saldo ou no limite")
    def apagar_transacao(id_: int, u: int = Depends(usuario)):
        return ok(gravar(u, sv.apagar_transacao, id_))

    @app.post("/api/metas", tags=["metas"])
    def criar_meta(d: e.MetaEntrada = Body(...), u: int = Depends(usuario)):
        return {"id": gravar(u, sv.salvar_meta, d)}

    @app.put("/api/metas/{id_}", tags=["metas"])
    def editar_meta(id_: int, d: e.MetaEntrada = Body(...), u: int = Depends(usuario)):
        return {"id": gravar(u, sv.salvar_meta, d, id_)}

    @app.delete("/api/metas/{id_}", tags=["metas"],
                summary="Apaga a meta e devolve às contas o que saiu delas",
                description="Meta com dinheiro guardado só é apagada com `{\"confirmar\": true}` no corpo "
                            "(ou `?confirmar=1`); sem isso a resposta é 409 com o valor guardado.")
    def apagar_meta(id_: int, request: Request, d: e.ApagarMetaEntrada | None = Body(None), u: int = Depends(usuario)):
        d = d or e.ApagarMetaEntrada()
        if request.query_params.get("confirmar") in ("1", "true"):
            d.confirmar = True
        return {"devolvido": gravar(u, sv.apagar_meta, id_, d)}

    @app.post("/api/metas/{id_}/aportes", tags=["metas"])
    def aportar(id_: int, d: e.AporteEntrada = Body(...), u: int = Depends(usuario)):
        return {"aplicado": gravar(u, sv.aportar_meta, id_, d)}

    @app.post("/api/compras-planejadas", tags=["compras planejadas"])
    def criar_planejada(d: e.PlanejadaEntrada = Body(...), u: int = Depends(usuario)):
        return {"id": gravar(u, sv.salvar_planejada, d)}

    @app.put("/api/compras-planejadas/{id_}", tags=["compras planejadas"])
    def editar_planejada(id_: int, d: e.PlanejadaEntrada = Body(...), u: int = Depends(usuario)):
        return {"id": gravar(u, sv.salvar_planejada, d, id_)}

    @app.delete("/api/compras-planejadas/{id_}", tags=["compras planejadas"])
    def apagar_planejada(id_: int, u: int = Depends(usuario)):
        return ok(gravar(u, sv.apagar_planejada, id_))

    @app.post("/api/compras-planejadas/{id_}/alternar", tags=["compras planejadas"], summary="Marca ou desmarca como comprado")
    def alternar_planejada(id_: int, u: int = Depends(usuario)):
        return ok(gravar(u, sv.alternar_planejada, id_))

    @app.post("/api/compras-rapidas", tags=["lista rápida"])
    def criar_rapida(d: e.RapidaEntrada = Body(...), u: int = Depends(usuario)):
        return {"id": gravar(u, sv.criar_rapida, d)}

    @app.post("/api/compras-rapidas/finalizar", tags=["lista rápida"], summary="Lança os itens marcados como uma despesa")
    def finalizar(d: e.FinalizarRapidasEntrada = Body(...), u: int = Depends(usuario)):
        return {"total": gravar(u, sv.finalizar_rapidas, d)}

    @app.put("/api/compras-rapidas/{id_}", tags=["lista rápida"])
    def editar_rapida(id_: int, d: e.RapidaAtualizacao = Body(...), u: int = Depends(usuario)):
        return ok(gravar(u, sv.atualizar_rapida, id_, d))

    @app.delete("/api/compras-rapidas/{id_}", tags=["lista rápida"])
    def apagar_rapida(id_: int, u: int = Depends(usuario)):
        return ok(gravar(u, sv.apagar_rapida, id_))

    @app.post("/api/migracao/localstorage", tags=["migração"], summary="Migração única dos dados do navegador antigo")
    def migrar(dados: dict = Body(...), u: int = Depends(usuario)):
        if config.demo:  # os ids do navegador antigo valem para um usuário só (o uso pessoal)
            raise sv.ErroDeNegocio("Rota não encontrada.", 404)
        return {"ignoradas": gravar(u, sv.migrar_localstorage, dados)}

    @app.post("/api/migracao/nada", tags=["migração"])
    def sem_migracao(u: int = Depends(usuario)):
        return ok(gravar(u, sv.marcar_sem_migracao))

    def buscar_nos_bancos(_corpo, u=USUARIO_LOCAL):
        if config.demo:  # as credenciais da Pluggy são do uso pessoal: na demo, o banco é inventado
            from .dados_demo import banco_exemplo
            return banco_exemplo()
        from backend import sincronizacao as sinc_v1
        with banco.transacao(escrita=False, usuario_id=u) as s:
            ultima = sv.ler_config(s, "pluggy_ultima_data")
        desde = sinc_v1.data_inicial_de(ultima)
        try:
            return app.state.pluggy.coletar(desde)
        except app.state.pluggy.ErroPluggy as erro:
            raise sv.ErroDeNegocio(str(erro), 502) from erro

    app.state.buscar_nos_bancos = buscar_nos_bancos

    @app.post("/api/sincronizar", tags=["sincronização"], summary="Busca contas, cartões e transações na Pluggy",
              description="No MODO=demo usa um \"Banco Exemplo\" inventado, nunca a Pluggy.")
    def sincronizar(corpo: dict | None = Body(None), u: int = Depends(usuario)):
        coletado = app.state.buscar_nos_bancos(corpo or {}, u)  # fora da transação: a Pluggy pode demorar
        return gravar(u, sv.gravar_sincronizacao, coletado, categoria_local, PULAR)

    # ----------------------------------------------------------- login (MODO=demo)
    if config.demo:
        from . import autenticacao as auth

        def sem_dono(funcao, *args):
            with banco.transacao(usuario_id=None) as s:
                return funcao(s, config, *args)

        @app.post("/api/auth/cadastro", tags=["login"], summary="Cria uma conta (email e senha) e já entra")
        def cadastro(dados: dict = Body(...)):
            return sem_dono(auth.cadastrar, dados)

        @app.post("/api/auth/entrar", tags=["login"], summary="Entra com email e senha; devolve o token")
        def entrar(dados: dict = Body(...)):
            return sem_dono(auth.entrar, dados)

        @app.post("/api/auth/visitante", tags=["login"], summary="Entra como visitante, com dados de exemplo, por 24 horas")
        def visitante():
            return sem_dono(auth.entrar_como_visitante)

        @app.get("/api/auth/eu", tags=["login"], summary="Quem é o dono do token")
        def eu(u: int = Depends(usuario)):
            with banco.transacao(escrita=False, usuario_id=None) as s:
                return auth.descrever(s.get(Usuario, u))

    # ----------------------------------------------------------- site
    @app.get("/", include_in_schema=False)
    @app.get("/index.html", include_in_schema=False)
    def pagina():
        return FileResponse(RAIZ / "index.html")

    app.mount("/css", StaticFiles(directory=RAIZ / "css"), name="css")
    app.mount("/js", StaticFiles(directory=RAIZ / "js"), name="js")

    return app


def inicializar_banco(config: Config):
    """Cria/atualiza as tabelas (Alembic) e, num banco novo, grava os dados de exemplo."""
    from .migracoes import atualizar
    atualizar(config.url_banco)
    banco = Banco(config.url_banco)
    try:
        with banco.transacao() as s:
            if sv.ler_config(s, "inicializado") is None:
                novo = s.query(sv.Conta).count() == 0 and s.query(sv.Categoria).count() == 0
                if novo and config.dados_iniciais and not config.demo:  # no demo, cada um ganha os seus
                    from .migracao_v1 import dados_iniciais
                    dados_iniciais(s)
                sv.gravar_config(s, "inicializado", sv.hoje().isoformat())
                return novo
            return False
    finally:
        banco.fechar()
