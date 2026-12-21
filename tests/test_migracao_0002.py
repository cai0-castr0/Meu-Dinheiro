"""Migração 0002 (multiusuário): leva os dados para o usuário local, volta sem perder
nada, preserva os contadores de id e deixa o banco igual aos modelos (api/modelos.py).

Roda no SQLite e, com MD_TESTE_POSTGRES, também no PostgreSQL. Só dados sintéticos."""
import pytest
from conftest import URL_POSTGRES, _url_pg
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from api.migracoes import atualizar, voltar

LINHAS_0001 = [
    "INSERT INTO configuracao (chave, valor) VALUES ('migrado_localstorage', 'nada'), ('pluggy_ultima_data', '2026-12-01')",
    "INSERT INTO categorias (chave, nome, cor, tipo, limite_mensal_centavos, ordem) VALUES "
    "('mercado', 'Mercado', '#fff', 'expense', 50000, 1), ('salario', 'Salário', NULL, 'income', 0, 2)",
    "INSERT INTO contas (id, nome, saldo_inicial_centavos, saldo_centavos, externo_id) VALUES "
    "(1, 'Corrente', 100000, 95000, NULL), (2, 'Banco Exemplo', 0, 5000, 'ext-1'), (3, 'Apagada', 0, 0, NULL)",
    "DELETE FROM contas WHERE id = 3",  # o próximo id de conta tem de ser 4, não 3
    "INSERT INTO cartoes (id, nome, limite_total_centavos, limite_usado_centavos, fechamento, vencimento, externo_id) VALUES "
    "(1, 'Cartão', 300000, 1990, 5, 12, NULL)",
    "INSERT INTO transacoes (id, titulo, data, categoria, tipo, valor_centavos, conta_id, cartao_id, externo_id) VALUES "
    "(1, 'Feira', '2026-12-02', 'mercado', 'expense', 5000, 1, NULL, NULL), "
    "(2, 'Padaria', '2026-12-03', 'mercado', 'expense', 1990, NULL, 1, NULL), "
    "(3, 'Pix', '2026-12-04', 'salario', 'income', 5000, 2, NULL, 'ext-t1')",
    "INSERT INTO metas (id, titulo, valor_alvo_centavos, categoria, data_limite, prioridade) VALUES "
    "(1, 'Viagem', 200000, 'mercado', '2027-06-01', 'Alta')",
    "INSERT INTO aportes_meta (id, meta_id, conta_id, data, valor_centavos) VALUES (1, 1, 1, '2026-12-05', 10000), (2, 1, NULL, '2026-12-06', 500)",
    "INSERT INTO compras_planejadas (id, nome, categoria, valor_estimado_centavos, data_desejada, prioridade, comprado) VALUES "
    "(1, 'Cadeira', 'mercado', 45000, NULL, 'Média', false)",
    "INSERT INTO compras_rapidas (id, nome, quantidade, valor_real_centavos, marcado) VALUES (1, 'Leite', 2, 899, true)",
    "INSERT INTO sincronizacoes (id, data_hora, novas, avisos) VALUES (1, '2026-12-04 10:00:00', 1, NULL)",
    "INSERT INTO transacoes_ignoradas (externo_id) VALUES ('ext-apagada')",
]
TABELAS = ("configuracao", "categorias", "contas", "cartoes", "metas", "transacoes", "aportes_meta",
           "compras_planejadas", "compras_rapidas", "sincronizacoes", "transacoes_ignoradas")


@pytest.fixture(params=["sqlite", "postgres"])
def url(request, tmp_path):
    if request.param == "sqlite":
        yield f"sqlite:///{tmp_path / 'm.db'}"
        return
    if not URL_POSTGRES:
        pytest.skip("defina MD_TESTE_POSTGRES para testar no PostgreSQL")
    admin = create_engine(URL_POSTGRES, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text("DROP DATABASE IF EXISTS md_m0002 WITH (FORCE)"))
        c.execute(text("CREATE DATABASE md_m0002"))
    yield _url_pg("md_m0002")
    with admin.connect() as c:
        c.execute(text("DROP DATABASE IF EXISTS md_m0002 WITH (FORCE)"))
    admin.dispose()


def _rodar(url, *sqls):
    from api.db import criar_engine  # chaves estrangeiras ligadas no SQLite, como na API
    eng = criar_engine(url)
    with eng.begin() as c:
        for sql in sqls:
            c.execute(text(sql))
    eng.dispose()


def _foto(url, sem=("usuario_id",)):
    """Todas as linhas de todas as tabelas, sem as colunas em `sem`, em ordem estável."""
    eng = create_engine(url)
    with eng.connect() as c:
        foto = {}
        for t in TABELAS:
            # str(): o SQLite devolve texto e o PostgreSQL, date/datetime; ".000000" é o mesmo instante
            linhas = [{k: (str(v).removesuffix(".000000") if v is not None else None) for k, v in r._mapping.items() if k not in sem}
                      for r in c.execute(text(f"SELECT * FROM {t}"))]
            foto[t] = sorted(linhas, key=lambda linha: sorted((k, v or "") for k, v in linha.items()))
    eng.dispose()
    return foto


def _proximo_id_de_conta(url):
    eng = create_engine(url)
    with eng.begin() as c:
        novo = c.execute(text("INSERT INTO contas (usuario_id, nome, saldo_inicial_centavos, saldo_centavos) "
                              "VALUES (1, 'Nova', 0, 0) RETURNING id")).scalar()
        c.execute(text("DELETE FROM contas WHERE id = :i"), {"i": novo})
    eng.dispose()
    return novo


def test_sobe_leva_tudo_para_o_usuario_local_e_desce_igual(url):
    atualizar(url, "0001")
    _rodar(url, *LINHAS_0001)
    if url.startswith("postgresql"):  # ids dados à mão não andam a sequência; a API real teria passado por ela
        _rodar(url, "SELECT setval(pg_get_serial_sequence('contas', 'id'), 3)")
    antes = _foto(url)
    atualizar(url)  # 0002
    depois = _foto(url, sem=())
    assert all(linha["usuario_id"] == "1" for t in TABELAS for linha in depois[t]), "linha sem o usuário local"
    assert _foto(url) == antes
    eng = create_engine(url)
    with eng.connect() as c:
        assert c.execute(text("SELECT id, email, senha_hash FROM usuarios")).all() == [(1, None, None)]
    eng.dispose()
    assert _proximo_id_de_conta(url) == 4  # o id 3 (apagado) não volta
    voltar(url, "0001")
    assert _foto(url) == antes
    atualizar(url)
    assert _foto(url) == antes


def test_desce_recusa_banco_com_outros_usuarios(url):
    atualizar(url)
    _rodar(url, "INSERT INTO usuarios (email, senha_hash, visitante, criado_em) VALUES ('a@exemplo.com', 'x', false, '2026-12-21 10:00:00')")
    with pytest.raises(RuntimeError, match="além do local"):
        voltar(url, "0001")
    eng = create_engine(url)
    with eng.connect() as c:
        assert c.execute(text("SELECT COUNT(*) FROM usuarios")).scalar() == 2  # nada mudou
    eng.dispose()


def test_chaves_por_usuario(url):
    """Dois usuários podem ter a mesma categoria e o mesmo externo_id; o mesmo usuário, não."""
    atualizar(url)
    _rodar(url, "INSERT INTO usuarios (id, email, visitante, criado_em) VALUES (2, 'b@exemplo.com', false, '2026-12-21 10:00:00')",
           "INSERT INTO categorias (usuario_id, chave, nome, tipo, limite_mensal_centavos, ordem) VALUES "
           "(1, 'mercado', 'Mercado', 'expense', 0, 1), (2, 'mercado', 'Mercado', 'expense', 0, 1)",
           "INSERT INTO contas (usuario_id, nome, saldo_inicial_centavos, saldo_centavos, externo_id) VALUES "
           "(1, 'A', 0, 0, 'mesmo'), (2, 'B', 0, 0, 'mesmo')")
    with pytest.raises(DBAPIError):
        _rodar(url, "INSERT INTO contas (usuario_id, nome, saldo_inicial_centavos, saldo_centavos, externo_id) VALUES (2, 'C', 0, 0, 'mesmo')")
    # a categoria da transação precisa ser do mesmo usuário (chave estrangeira composta)
    with pytest.raises(DBAPIError):
        _rodar(url, "INSERT INTO usuarios (id, email, visitante, criado_em) VALUES (3, 'c@exemplo.com', false, '2026-12-21 10:00:00')",
               "INSERT INTO contas (id, usuario_id, nome, saldo_inicial_centavos, saldo_centavos) VALUES (50, 3, 'C', 0, 0)",
               "INSERT INTO transacoes (usuario_id, titulo, data, categoria, tipo, valor_centavos, conta_id) "
               "VALUES (3, 'x', '2026-12-01', 'mercado', 'expense', 1, 50)")


def test_banco_migrado_igual_aos_modelos(url):
    """O que o Alembic cria é o que api/modelos.py descreve (nada faltando, nada sobrando)."""
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    from api.modelos import Base
    atualizar(url)
    eng = create_engine(url)
    with eng.connect() as c:
        diferencas = compare_metadata(MigrationContext.configure(c), Base.metadata)
    eng.dispose()
    assert diferencas == []
