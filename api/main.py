"""App FastAPI da v2: rotas /api/* (mesmo contrato da v1), proteções HTTP e o site.

    py -m api            # http://localhost:8080 (Swagger em /docs)

Proteções (as mesmas da v1, itens 7, 19, 20 e 21 do relatório):
- Host precisa ser localhost/127.0.0.1 (421), Origin de outro site é recusado (403);
- corpo só JSON (415), até 1 MB (413); JSON quebrado, NaN e não-objeto dão 400;
- só index.html, css/ e js/ são servidos: nada de dados/, backend/, .git, listagem de pasta ou %00.
"""
import logging
from contextlib import asynccontextmanager
import mimetypes
from fastapi import Body, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import esquemas as e
from . import servicos as sv
from .config import RAIZ, Config
from .db import Banco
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
    config = config or Config.do_ambiente()
    banco = Banco(config.url_banco)
    @asynccontextmanager
    async def ciclo(_app):
        yield
        banco.fechar()

    app = FastAPI(lifespan=ciclo, title="Meu Dinheiro API", version="2.0.0", description=DESCRICAO,
                  openapi_tags=[{"name": n} for n in ("estado", "contas", "cartões", "categorias", "transações", "metas",
                                                       "compras planejadas", "lista rápida", "migração", "sincronização")])
    app.state.config = config
    app.state.banco = banco
    app.add_middleware(ProtecoesHttp, hosts=config.hosts_permitidos, tamanho_maximo=config.tamanho_maximo)

    from backend import pluggy
    from backend.sincronizacao import PULAR, categoria_local
    app.state.pluggy = pluggy

    def situacao(s):
        return sv.situacao_sincronizacao(s, app.state.pluggy.configurada)

    # ----------------------------------------------------------- erros
    @app.exception_handler(sv.ErroDeNegocio)
    async def _negocio(request, exc):
        return _resposta_erro(exc.status, exc.mensagem)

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

    def gravar(funcao, *args):
        try:
            with banco.transacao() as s:
                return funcao(s, *args)
        except (KeyError, TypeError, ValueError) as erro:  # dado malformado (ex.: migração sem um campo)
            log.warning("Dados recusados: %r", erro)
            raise sv.ErroDeNegocio("Dados inválidos.")

    def ler(funcao, *args):
        with banco.transacao(escrita=False) as s:
            return funcao(s, *args)

    def ok(resultado):
        return {"ok": True} if resultado is None else resultado

    # ----------------------------------------------------------- rotas
    @app.get("/api/estado", tags=["estado"], summary="Tudo o que o painel precisa")
    def estado():
        return ler(sv.estado, situacao)

    @app.post("/api/contas", tags=["contas"])
    def criar_conta(d: e.ContaEntrada = Body(...)):
        return {"id": gravar(sv.salvar_conta, d)}

    @app.put("/api/contas/{id_}", tags=["contas"])
    def editar_conta(id_: int, d: e.ContaEntrada = Body(...)):
        return {"id": gravar(sv.salvar_conta, d, id_)}

    @app.delete("/api/contas/{id_}", tags=["contas"])
    def apagar_conta(id_: int):
        return ok(gravar(sv.apagar_conta, id_))

    @app.post("/api/cartoes", tags=["cartões"])
    def criar_cartao(d: e.CartaoEntrada = Body(...)):
        return {"id": gravar(sv.salvar_cartao, d)}

    @app.put("/api/cartoes/{id_}", tags=["cartões"])
    def editar_cartao(id_: int, d: e.CartaoEntrada = Body(...)):
        return {"id": gravar(sv.salvar_cartao, d, id_)}

    @app.delete("/api/cartoes/{id_}", tags=["cartões"])
    def apagar_cartao(id_: int):
        return ok(gravar(sv.apagar_cartao, id_))

    @app.put("/api/categorias/{chave}", tags=["categorias"], summary="Muda o limite mensal do orçamento")
    def limite_categoria(chave: str, d: e.LimiteCategoriaEntrada = Body(...)):
        return ok(gravar(sv.atualizar_limite_categoria, chave, d))

    @app.post("/api/transacoes", tags=["transações"])
    def criar_transacao(d: e.TransacaoEntrada = Body(...)):
        return {"id": gravar(sv.criar_transacao, d)}

    @app.put("/api/transacoes/{id_}", tags=["transações"])
    def editar_transacao(id_: int, d: e.TransacaoEntrada = Body(...)):
        return {"id": gravar(sv.atualizar_transacao, id_, d)}

    @app.delete("/api/transacoes/{id_}", tags=["transações"], summary="Apaga e estorna no saldo ou no limite")
    def apagar_transacao(id_: int):
        return ok(gravar(sv.apagar_transacao, id_))

    @app.post("/api/metas", tags=["metas"])
    def criar_meta(d: e.MetaEntrada = Body(...)):
        return {"id": gravar(sv.salvar_meta, d)}

    @app.put("/api/metas/{id_}", tags=["metas"])
    def editar_meta(id_: int, d: e.MetaEntrada = Body(...)):
        return {"id": gravar(sv.salvar_meta, d, id_)}

    @app.delete("/api/metas/{id_}", tags=["metas"],
                summary="Apaga a meta e devolve às contas o que saiu delas",
                description="Meta com dinheiro guardado só é apagada com `{\"confirmar\": true}` no corpo "
                            "(ou `?confirmar=1`); sem isso a resposta é 409 com o valor guardado.")
    def apagar_meta(id_: int, request: Request, d: e.ApagarMetaEntrada | None = Body(None)):
        d = d or e.ApagarMetaEntrada()
        if request.query_params.get("confirmar") in ("1", "true"):
            d.confirmar = True
        return {"devolvido": gravar(sv.apagar_meta, id_, d)}

    @app.post("/api/metas/{id_}/aportes", tags=["metas"])
    def aportar(id_: int, d: e.AporteEntrada = Body(...)):
        return {"aplicado": gravar(sv.aportar_meta, id_, d)}

    @app.post("/api/compras-planejadas", tags=["compras planejadas"])
    def criar_planejada(d: e.PlanejadaEntrada = Body(...)):
        return {"id": gravar(sv.salvar_planejada, d)}

    @app.put("/api/compras-planejadas/{id_}", tags=["compras planejadas"])
    def editar_planejada(id_: int, d: e.PlanejadaEntrada = Body(...)):
        return {"id": gravar(sv.salvar_planejada, d, id_)}

    @app.delete("/api/compras-planejadas/{id_}", tags=["compras planejadas"])
    def apagar_planejada(id_: int):
        return ok(gravar(sv.apagar_planejada, id_))

    @app.post("/api/compras-planejadas/{id_}/alternar", tags=["compras planejadas"], summary="Marca ou desmarca como comprado")
    def alternar_planejada(id_: int):
        return ok(gravar(sv.alternar_planejada, id_))

    @app.post("/api/compras-rapidas", tags=["lista rápida"])
    def criar_rapida(d: e.RapidaEntrada = Body(...)):
        return {"id": gravar(sv.criar_rapida, d)}

    @app.post("/api/compras-rapidas/finalizar", tags=["lista rápida"], summary="Lança os itens marcados como uma despesa")
    def finalizar(d: e.FinalizarRapidasEntrada = Body(...)):
        return {"total": gravar(sv.finalizar_rapidas, d)}

    @app.put("/api/compras-rapidas/{id_}", tags=["lista rápida"])
    def editar_rapida(id_: int, d: e.RapidaAtualizacao = Body(...)):
        return ok(gravar(sv.atualizar_rapida, id_, d))

    @app.delete("/api/compras-rapidas/{id_}", tags=["lista rápida"])
    def apagar_rapida(id_: int):
        return ok(gravar(sv.apagar_rapida, id_))

    @app.post("/api/migracao/localstorage", tags=["migração"], summary="Migração única dos dados do navegador antigo")
    def migrar(dados: dict = Body(...)):
        return {"ignoradas": gravar(sv.migrar_localstorage, dados)}

    @app.post("/api/migracao/nada", tags=["migração"])
    def sem_migracao():
        return ok(gravar(sv.marcar_sem_migracao))

    def buscar_nos_bancos(_corpo):
        from backend import sincronizacao as sinc_v1
        with banco.transacao(escrita=False) as s:
            ultima = sv.ler_config(s, "pluggy_ultima_data")
        desde = sinc_v1.data_inicial_de(ultima)
        try:
            return app.state.pluggy.coletar(desde)
        except app.state.pluggy.ErroPluggy as erro:
            raise sv.ErroDeNegocio(str(erro), 502)

    app.state.buscar_nos_bancos = buscar_nos_bancos

    @app.post("/api/sincronizar", tags=["sincronização"], summary="Busca contas, cartões e transações na Pluggy")
    def sincronizar(corpo: dict | None = Body(None)):
        coletado = app.state.buscar_nos_bancos(corpo or {})  # fora da transação: a Pluggy pode demorar
        return gravar(sv.gravar_sincronizacao, coletado, categoria_local, PULAR)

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
                if novo and config.dados_iniciais:
                    from .migracao_v1 import dados_iniciais
                    dados_iniciais(s)
                sv.gravar_config(s, "inicializado", sv.hoje().isoformat())
                return novo
            return False
    finally:
        banco.fechar()
