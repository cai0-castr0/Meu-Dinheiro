# Meu Dinheiro Analytics

Engenharia e análise de dados sobre o Meu Dinheiro, sempre com **dados fictícios** gerados
pelo `scripts/seed.py` (nada aqui lê ou grava em `dados/`; o código recusa e os testes conferem).

![Painel do Analytics](../docs/analytics-painel.png)

```
seed (banco v2 fictício) ──► extrair ──► transformar + validar ──► carregar ──► dw (estrela)
                               └──────────── fluxo Prefect (retry, logs, todo dia 6h) ───┘      │
                                                                       PostgreSQL / Parquet / DuckDB
                                                                                    │
                                                          analytics/sql/*.sql ──► painel Streamlit
```

| Arquivo | O que faz |
|---|---|
| `etl.py` | extrai do banco da API v2 (SQLite ou PostgreSQL), limpa, monta o esquema estrela, valida as chaves e carrega em PostgreSQL, Parquet ou DuckDB |
| `fluxo.py` | o mesmo ETL como fluxo do **Prefect**: tarefas com retry (só para falha passageira), logs e agendamento diário |
| `sql/` | 8 consultas analíticas comentadas (CTEs e funções de janela: `LAG`, `RANK`, `ROW_NUMBER`, `SUM/AVG OVER`), em SQL que roda igual no DuckDB e no PostgreSQL |
| `consultas.py` | lê o `dw` de qualquer destino e roda as consultas |
| `previsao.py` | previsão da despesa do mês, escolhendo entre três métodos simples pelo menor erro num backtest de 6 meses |
| `painel.py` | painel **Streamlit**: receita × despesa, saldo acumulado, evolução e média móvel, gasto por categoria, uso dos cartões, metas, previsão e as consultas |
| `docker-compose.yml` | warehouse PostgreSQL + servidor Prefect + pipeline + painel |

## Esquema estrela (`dw`)

| Tabela | Grão | Colunas principais |
|---|---|---|
| `fato_transacao` | uma transação | `data_id`, `tipo_id`, `categoria_id`, `conta_id`, `valor_centavos`, `valor_assinado_centavos` |
| `dim_tempo` | um dia (sem buracos) | `data`, `ano`, `trimestre`, `mes`, `ano_mes`, `dia_semana`, `fim_de_semana` |
| `dim_categoria` | uma categoria | `chave`, `nome`, `tipo`, `limite_mensal_centavos` |
| `dim_conta` | conta ou cartão (de onde saiu o dinheiro) | `origem` (conta/cartao), `nome`, `limite_total_centavos` |
| `dim_tipo` | receita ou despesa | `tipo`, `nome`, `sinal` |
| `foto_cartao`, `foto_meta` | fotografia do dia da carga | uso do limite; valor guardado e progresso das metas |

Valores ficam em **centavos** (inteiros), como na API: somas exatas, sem erro de arredondamento.
A limpeza tira espaços sobrando dos títulos, descarta tipo inválido, valor zerado e linha repetida,
e manda categoria apagada para "Sem categoria". Antes de carregar, `validar()` confere chave
primária e estrangeiras; no PostgreSQL e no DuckDB elas também viram restrições de verdade, e a
carga troca o schema inteiro numa transação (ou entra o `dw` novo inteiro, ou fica o antigo).

## Como rodar

Tudo com um comando (precisa do Docker):

```
docker compose -f analytics/docker-compose.yml up --build
```

Painel em http://localhost:8501 e Prefect (execuções, retries e logs) em http://localhost:4200.
O pipeline roda o ETL ao subir e depois todo dia às 6h (Brasília). `down -v` apaga o warehouse.

Sem Docker, com Python:

```
py -m pip install -r analytics/requirements-fluxo.txt
py -m analytics.etl --seed --destino parquet:analytics/saida            # só o ETL
py -m analytics.fluxo --destino parquet:analytics/saida                 # o mesmo, pelo Prefect
set MD_ANALYTICS_FONTE=parquet:analytics/saida  &&  py -m streamlit run analytics/painel.py
```

`--destino` aceita `parquet:PASTA`, `duckdb:ARQUIVO` (não chame o arquivo de `dw.duckdb`, que
conflita com o nome do schema) ou uma URL do PostgreSQL. `analytics/saida/` não vai para o git.

## Versão publicada (gratuita)

- O workflow [Analytics diário](../.github/workflows/analytics.yml) roda o mesmo fluxo do Prefect
  todo dia no GitHub Actions e grava o `dw` em Parquet e DuckDB no branch `analytics-publicado`.
- Sem `MD_ANALYTICS_FONTE`, o painel lê esses Parquet; se não conseguir, faz o ETL na hora a partir do seed.
- O painel está no ar em https://meu-dinheiro-painel.streamlit.app/, publicado no **Streamlit Community Cloud**:
  app `analytics/painel.py`, branch `main`; ele instala `analytics/requirements.txt`.
- Depois de 12 horas sem visitas o Streamlit coloca o painel para dormir; qualquer visitante pode
  acordá-lo pelo botão que aparece na página.
- O Prefect não tem hospedagem gratuita simples para isto; ele fica reproduzível pelo `docker compose`.

## Previsão

`previsao.py` compara três métodos fáceis de explicar: média dos 3 últimos meses, média ponderada
(pesos 3, 2 e 1) e sazonal (mesmo mês do ano anterior corrigido pela tendência). Para cada um dos
últimos 6 meses fechados, cada método prevê usando só os meses anteriores (backtest); vence o de
menor **MAE** (erro absoluto médio, em reais), e o painel mostra também o **MAPE** (erro percentual).

## Testes

`tests/test_analytics.py`: trava de `dados/`, somas do esquema estrela iguais às da origem, limpeza,
validação de chaves, Parquet e DuckDB iguais, cada consulta SQL (e, com `MD_TESTE_POSTGRES`, o mesmo
resultado no PostgreSQL), previsão, fluxo do Prefect, retry e o painel (Streamlit `AppTest`).
