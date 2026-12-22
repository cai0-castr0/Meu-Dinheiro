# Meu Dinheiro: texto para o portfólio

**Meu Dinheiro** é o painel de finanças pessoais que eu uso no dia a dia, transformado num
projeto completo de software e de dados.

**Problema.** Planilhas e aplicativos de banco não juntavam contas, cartões, orçamento e metas
do jeito que eu queria, e eu não queria entregar meus dados a um serviço de terceiros. Precisava
de algo que rodasse no meu computador, com os dados num banco meu, e que eu pudesse mostrar
publicamente sem expor nada real.

**O que construí.**
- Painel em React com 8 telas, que funciona no computador (dados reais em SQLite) e numa demo
  pública que roda inteira no navegador, com SQLite em WebAssembly e dados fictícios.
- Duas versões do back-end com as mesmas rotas: uma em Python puro e outra em FastAPI +
  SQLAlchemy + Alembic, com PostgreSQL, dinheiro em centavos, login com JWT e modo visitante.
- Sincronização com os bancos via Open Finance (Pluggy).
- Camada de dados: ETL em pandas para um esquema estrela, orquestrado pelo Prefect, consultas SQL
  com funções de janela, previsão de gastos validada por backtest e painel em Streamlit.
- CI no GitHub Actions: lint, testes no SQLite e no PostgreSQL, testes no Chrome, imagens Docker
  e o pipeline de dados subindo inteiro a cada push.

**Desafios.**
- Garantir que a demo do navegador e a API se comportassem igual: um teste de paridade manda
  milhares de pedidos aleatórios para as duas e compara resposta e banco, pedido a pedido.
- Concorrência: cliques simultâneos geravam estorno em dobro; resolvi com gravações em fila e
  provei com testes de 200 pedidos ao mesmo tempo que fecham no centavo.
- Evoluir o esquema sem perder dados: migrações reversíveis, testadas em cópias sintéticas e nos
  dois bancos, incluindo a que tornou o sistema multiusuário.
- Separar dados reais de dados públicos: travas no git, no CI e no código, e tudo o que é
  público vem de um gerador de dados fictícios reproduzível.

**Resultados.** Mais de 500 testes automáticos com 91% de cobertura (linhas e ramos), um teste de estresse que
achou e corrigiu 28 problemas, demo pública sem custo e sem login, e tudo reproduzível com
`docker compose up`.

**Stack.** React, Python, FastAPI, Pydantic, SQLAlchemy, Alembic, SQLite, PostgreSQL, sql.js,
pandas, DuckDB, Parquet, Prefect, Streamlit, Docker, GitHub Actions, pytest, Playwright.

Links: [demo](https://cai0-castr0.github.io/Meu-Dinheiro/) · [painel de dados](https://meu-dinheiro-painel.streamlit.app/) · [código](https://github.com/cai0-castr0/Meu-Dinheiro)
