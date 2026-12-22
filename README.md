# Meu Dinheiro — Painel financeiro

[![CI](https://github.com/cai0-castr0/Meu-Dinheiro/actions/workflows/ci.yml/badge.svg)](https://github.com/cai0-castr0/Meu-Dinheiro/actions/workflows/ci.yml)
[![Cobertura](https://raw.githubusercontent.com/cai0-castr0/Meu-Dinheiro/selos/cobertura.svg)](https://github.com/cai0-castr0/Meu-Dinheiro/actions/workflows/ci.yml)

Painel de finanças pessoais que eu uso no dia a dia, com os meus dados num SQLite local, e que
virou um projeto de portfólio completo: duas versões do back-end testadas uma contra a outra, uma
demo pública que roda **inteira no navegador**, API com login e modo visitante, CI/CD com
contêineres e uma camada de engenharia de dados com warehouse, orquestração e painel analítico.

| Demo | Onde | Como |
|---|---|---|
| **Painel** (demo no navegador) | https://cai0-castr0.github.io/Meu-Dinheiro/ | abre direto, sem login; SQLite em WebAssembly com dados fictícios |
| **API com login e visitante** | `docker compose up` | FastAPI + PostgreSQL; "Entrar como visitante" cria uma conta de 24 h |
| **Analytics** (painel de dados) | https://meu-dinheiro-painel.streamlit.app/ | abre direto, sem login; Streamlit lendo os Parquet que o GitHub Actions gera todo dia, com dados fictícios |
| **Analytics completo** | `docker compose -f analytics/docker-compose.yml up --build` | warehouse + Prefect + painel Streamlit |

<p>
  <img src="docs/captura-computador.png" alt="Visão geral do painel no computador" width="72%">
  <img src="docs/captura-celular.png" alt="Visão geral do painel no celular" width="24%">
</p>

Telas: Visão geral, Contas bancárias (com extrato e sincronização), Cartões de
crédito, Transações (filtros e gráficos), Orçamento por categoria, Metas
financeiras (com aportes), Compras planejadas e Lista rápida de mercado.

<img src="docs/login-visitante.gif" alt="Login e modo visitante da API" width="60%">

## Arquitetura

```mermaid
flowchart LR
  subgraph Navegador
    UI["Painel React<br/>(sem build)"] --> API_JS["js/data/api.js<br/>interface única"]
    API_JS -->|"demo (GitHub Pages)"| DEMO["demo.js<br/>SQLite em WebAssembly"]
  end
  API_JS -->|"fetch /api"| V1["v1: servidor.py<br/>Python puro"]
  API_JS -->|"fetch /api + JWT"| V2["API v2: FastAPI<br/>Pydantic + SQLAlchemy"]
  V1 --> SQLITE[("SQLite<br/>uso pessoal")]
  V2 --> SQLITE
  V2 --> PG[("PostgreSQL<br/>Docker / nuvem")]
  V1 & V2 -.->|"sincronização"| PLUGGY["Pluggy<br/>Open Finance"]
  SEED["scripts/seed.py<br/>dados fictícios"] --> ETL["analytics/etl.py<br/>fluxo Prefect"]
  ETL --> DW[("dw: esquema estrela<br/>PostgreSQL / Parquet / DuckDB")]
  DW --> ST["Painel Streamlit"]
```

- **Duas versões do back-end, mesmas rotas.** A v1 (biblioteca padrão do Python) é a que roda
  no uso pessoal; a v2 (FastAPI) traz validação declarativa, centavos, migrações e login. A mesma
  suíte roda contra as duas, e um teste de paridade compara as respostas pedido a pedido.
- **Uma interface no front, dois adaptadores.** As telas só falam com `api.js`; por baixo, ou é
  HTTP, ou é a demo, que atende as mesmas rotas dentro do navegador sobre o mesmo esquema SQL.
- **Dados reais nunca saem do computador.** `dados/` fica fora do git (com trava no pre-commit e
  no CI), testes usam bancos temporários, demo e Analytics usam só o seed fictício.

As decisões estão registradas em [docs/adr/](docs/adr/README.md).

## Stack

| Camada | Tecnologias |
|---|---|
| Front | React 18, JSX compilado no navegador (Babel), Tailwind, gráficos em SVG próprios |
| Back-end v1 | Python 3 (só biblioteca padrão), `http.server`, `sqlite3` |
| Back-end v2 | FastAPI, Pydantic 2, SQLAlchemy 2, Alembic, PyJWT, argon2, Uvicorn |
| Bancos | SQLite (WAL), PostgreSQL 16, sql.js (SQLite em WebAssembly) |
| Dados | pandas, DuckDB, Parquet (pyarrow), Prefect 3, Streamlit, Altair |
| Integração | Pluggy (Open Finance) |
| Qualidade | pytest + cobertura, Playwright (Chrome), ruff, pre-commit, GitHub Actions, Docker Compose |

## Começo rápido

```
py servidor.py                                   # uso pessoal (v1): http://localhost:8080
py -m pip install -r requirements-dev.txt
py -m api                                        # mesma coisa na API v2: http://localhost:8000 (docs em /docs)
py -m pytest                                     # testes (v1 e v2)
docker compose up                                # API com login e visitante + PostgreSQL (veja .env.example)
docker compose -f analytics/docker-compose.yml up --build     # Analytics
```

## Bugs encontrados e como corrigi

Um teste de estresse (servidor real, milhares de pedidos aleatórios, concorrência e navegador
automatizado) achou 23 problemas na primeira versão e mais 5 numa segunda rodada. Os mais
interessantes, todos hoje cobertos por teste automático:

| Problema | Causa | Correção |
|---|---|---|
| Estorno em dobro e cobrança repetida com cliques simultâneos | duas requisições liam o mesmo saldo e gravavam por cima | gravações em fila (`BEGIN IMMEDIATE` + WAL); teste com 200 receitas e 60 compras simultâneas fecha no centavo |
| `database is locked` sob carga | conexões disputando o arquivo sem espera | modo WAL e espera de 30 s; na v2, transação por pedido |
| Tela em branco com data nula ou valor `Infinity` | o servidor aceitava e o React quebrava ao formatar | validação (`NaN`, `Infinity`, > R$ 1 bilhão, datas impossíveis) e tela de erro por aba |
| Migração vazia apagava o banco | a rota de importar substituía tudo pelo que chegasse | migração só uma vez e nunca com corpo vazio; depois, recusada para sempre |
| Saldo errado no último centavo | dinheiro em ponto flutuante (`REAL`) | v2 em centavos inteiros ([ADR 0003](docs/adr/0003-dinheiro-em-centavos.md)) |
| Vencimento do cartão um dia antes | data da Pluggy à meia-noite UTC convertida para Brasília | meia-noite UTC tratada como data sem hora |
| Cada sincronização "gastava" ids | `INSERT OR IGNORE` avança o AUTOINCREMENT mesmo sem gravar | a transação já existente é pulada antes do INSERT |
| Conexões recusadas com 40 pedidos ao mesmo tempo | fila de conexões padrão do Python (5) | servidor com fila de 128 |
| Página rolando para o lado no celular | tabela para leitores de tela sem largura contida | tabela dentro de um `div` `sr-only` |
| Pastas listadas e servidor caindo com `%00` na URL | o servidor de arquivos padrão listava diretórios e não tratava o byte nulo | lista fechada de caminhos públicos; o resto (inclusive `..%2f`, `%2e%2e`, `%00`) responde 404 |

O último achado, a falta de **pagamento de fatura** do cartão, também foi resolvido (veja
[Pagar a fatura do cartão](#pagar-a-fatura-do-cartão)). Relatório completo em [tests/RELATORIO.md](tests/RELATORIO.md).

## Uso pessoal (v1)

Dentro desta pasta, rode:

```
py servidor.py
```

(ou `python servidor.py`) e abra **http://localhost:8080**. Para outra porta:
`py servidor.py 9000`. Ctrl+C para parar.

Na primeira vez o servidor cria `dados/meu-dinheiro.db` com o esquema e os
dados de exemplo. Se o navegador tinha dados da versão antiga (localStorage),
eles são migrados para o banco uma única vez, automaticamente.

> O `python -m http.server` não serve mais: sem o `servidor.py` não há API e o
> painel mostra a tela "Não foi possível falar com o servidor".

## Como funciona

```
navegador (React)  --fetch /api/...-->  servidor.py  -->  backend/  -->  dados/meu-dinheiro.db
```

- O front-end nunca grava nada sozinho: cada ação chama a API, e o servidor
  aplica as regras (por exemplo, lançar uma transação e mexer no saldo da conta)
  dentro de uma única transação SQL. Depois o painel recarrega o estado do banco.
- O servidor só entrega `index.html`, `css/` e `js/`. A pasta `dados/` e o
  código Python não podem ser baixados pelo navegador, e o painel não tem
  exportação de JSON/SQL.
- O servidor escuta só em `127.0.0.1` (este computador) e recusa pedidos de
  outros sites (confere `Host` e `Origin`), corpos que não sejam JSON e corpos
  acima de 1 MB.
- As gravações entram numa fila (`BEGIN IMMEDIATE`, banco em modo WAL): dois
  pedidos ao mesmo tempo nunca leem o mesmo saldo e gravam por cima um do outro.

## Estrutura

```
servidor.py                 inicia tudo: cria/abre o banco e sobe site + API
backend/esquema.sql         CREATE TABLE das 12 tabelas, chaves estrangeiras e índices
backend/dados_iniciais.sql  dados de exemplo gravados quando o banco é criado
backend/banco.py            conexão SQLite, transação atômica, criação e atualização (migração) do banco
backend/repositorio.py      regras de negócio e consultas SQL de cada tela
backend/rotas.py            servidor HTTP: rotas /api/... e arquivos do site
backend/pluggy.py           busca contas, cartões e transações na API da Pluggy (Open Finance)
backend/sincronizacao.py    grava no banco o que veio da Pluggy (sem duplicar) e mapeia as categorias
backend/pluggy.exemplo.json modelo do arquivo de credenciais dados/pluggy.json
api/                        API v2: FastAPI (main.py), modelos SQLAlchemy, validação Pydantic, regras (servicos.py),
                            login do MODO=demo (autenticacao.py, limites.py, dados_demo.py)
Dockerfile, docker-compose.yml  API v2 em MODO=demo + PostgreSQL (docker compose up)
migrations/                 migrações do Alembic da v2 (alembic.ini na raiz)
scripts/migrar_banco_v1.py  converte um banco da v1 para a v2 (sempre numa cópia)
dados/meu-dinheiro.db       o banco (criado na 1ª execução, fora do Git)
dados/pluggy.json           suas credenciais da Pluggy (você cria; fora do Git)
tests/                      testes automáticos (pytest) e o relatório do teste de estresse
scripts/seed.py             gera um banco com dados fictícios (Faker, semente fixa) para testes e demo
PLANO.md                    plano de evolução do projeto, fase a fase
docs/                       capturas de tela e GIF deste README; docs/adr/ com as decisões de arquitetura
analytics/                  ETL, esquema estrela, consultas SQL, previsão, fluxo Prefect e painel Streamlit
.github/workflows/          CI (lint, testes, navegador, Docker, Analytics) e o ETL diário publicado

index.html                  página principal: carrega bibliotecas, CSS e scripts na ordem
css/styles.css              estilos globais
js/core/icones.jsx          hooks do React (useState etc.), ícones SVG e <Icon>
js/core/categorias.js       categorias de receita, catMap, priorityStyle
js/core/helpers.js          formatMoney, formatDate, todayISO, isCurrentMonth, monthLabel,
                            parseValor (aceita vírgula), valorParaCampo, isoParaBR/brParaISO (datas DD/MM/AAAA)
js/data/demo.js             modo demonstração: as regras da API v2 em JS sobre SQLite no navegador (sql.js)
js/data/demo-dados.js       esquema SQL e dados fictícios da demonstração (gerado por scripts/gerar_demo.py)
js/data/api.js              camada de dados: dois adaptadores (servidor ou navegador) com a mesma interface
js/components/...           Field, ProgressBar, Toast, ModalShell, OrigemSelect, CampoValor, CampoData,
                            Sidebar, TopBar, TransactionModal, TelaEntrar (login do MODO=demo)
js/components/graficos.jsx  gráficos das telas (colunas, linha, barras, barra dividida, anel), em HTML/SVG sem biblioteca
js/screens/01..08           uma tela por arquivo
js/app.jsx                  componente App: carrega o estado do servidor e chama a API
```

## API

| Método | Rota | O que faz |
|---|---|---|
| GET | `/api/estado` | tudo que o painel mostra |
| POST / PUT / DELETE | `/api/contas[/id]` | cria, edita, apaga conta (não apaga se tiver transações) |
| POST / PUT / DELETE | `/api/cartoes[/id]` | idem para cartões |
| POST | `/api/cartoes/id/pagamentos` | paga a fatura: tira da conta e libera o limite (`valor`, `contaId`, `data`) |
| DELETE | `/api/cartoes/id/pagamentos/id` | desfaz um pagamento |
| PUT | `/api/categorias/chave` | muda o limite mensal do orçamento |
| POST / PUT / DELETE | `/api/transacoes[/id]` | lança, edita, apaga e ajusta saldo/limite |
| POST / PUT / DELETE | `/api/metas[/id]` | metas financeiras (apagar devolve os aportes às contas) |
| POST | `/api/metas/id/aportes` | aporte: tira da conta e soma na meta |
| POST / PUT / DELETE | `/api/compras-planejadas[/id]` | compras planejadas |
| POST | `/api/compras-planejadas/id/alternar` | marca/desmarca como comprado |
| POST / PUT / DELETE | `/api/compras-rapidas[/id]` | itens da lista rápida |
| POST | `/api/compras-rapidas/finalizar` | lança os itens marcados como uma despesa |
| POST | `/api/sincronizar` | busca os dados nos bancos (Pluggy) e grava sem duplicar |

## Pagar a fatura do cartão

Na tela **Cartões de crédito**, o botão **Pagar fatura** pede a conta, o valor e a data. O dinheiro
sai da conta e o limite volta a ficar disponível. Em **Ver pagamentos** fica o histórico, e a lixeira
desfaz um pagamento lançado errado.

- O pagamento não é uma despesa: cada compra já contou no dia em que foi feita. Por isso ele não
  aparece em Transações nem no Orçamento.
- O valor começa com tudo o que está utilizado no cartão. O painel não separa a fatura fechada das
  compras do próximo mês: para pagar só a fechada (ou uma parte), mude o valor.
- A conta pode ficar negativa, como em qualquer despesa; o formulário avisa antes.
- O limite utilizado nunca fica negativo. Apagar uma compra de uma fatura já paga não devolve o
  dinheiro do pagamento: se for o caso, desfaça o pagamento **antes** de apagar a compra.
- Cartão sincronizado com o banco não tem o botão: o limite dele já vem do banco.

A tabela nova (`pagamentos_fatura`) é criada sozinha quando o servidor sobe, sem mudar nada nas outras.
**Faça uma cópia de `dados/meu-dinheiro.db` antes**, com o servidor parado. Para voltar atrás basta
usar a versão anterior do código: ela ignora a tabela.

## API v2 (FastAPI)

Uma segunda versão do back-end, em `api/`, com **FastAPI**, **SQLAlchemy 2** e
**Alembic**. Ela atende as mesmas rotas acima com o mesmo formato, então o mesmo
front-end funciona com as duas. A v1 (`py servidor.py`) continua funcionando e
não precisa de nada instalado.

```
py -m pip install -r requirements.txt
py -m api                        # http://localhost:8080, documentação em http://localhost:8080/docs
py -m api 9000 --banco C:\temp\demo.db
```

O que muda por dentro:

| | v1 (`backend/`) | v2 (`api/`) |
|---|---|---|
| Servidor | `http.server` da biblioteca padrão | FastAPI + uvicorn |
| Banco | SQL escrito à mão, só SQLite | SQLAlchemy 2: SQLite (uso pessoal) ou PostgreSQL (`DATABASE_URL`) |
| Esquema | `esquema.sql` + ALTER TABLE no código | migrações do Alembic (`migrations/`), reversíveis |
| Dinheiro | `REAL` arredondado | inteiro em centavos (`BIGINT`) |
| Saldo da conta | um número só | saldo inicial separado: mudar o inicial não apaga o efeito das transações |
| Valor guardado da meta | coluna própria | sempre a soma dos aportes |
| Apagar meta com dinheiro guardado | apaga direto | pede `{"confirmar": true}` (o painel manda depois do clique de confirmação) |
| Validação | funções `_texto`, `_numero`... | Pydantic, com as mesmas mensagens |
| Documentação | esta tabela | Swagger automático em `/docs` |

As proteções são as mesmas: só `localhost`, `Origin` de outro site recusado,
corpo só JSON e até 1 MB, nada fora de `index.html`, `css/` e `js/` é servido.
Para concorrência, a v2 usa `BEGIN IMMEDIATE` no SQLite e
`UPDATE ... RETURNING` / `SELECT ... FOR UPDATE` no PostgreSQL.

### Passar o seu banco da v1 para a v2

Faça isso só quando quiser, e sempre numa cópia:

1. Pare o servidor e faça um backup de `dados/meu-dinheiro.db`.
2. Copie o arquivo para outra pasta, por exemplo `C:\copia\meu-dinheiro.db`.
3. Rode:
   ```
   py scripts/migrar_banco_v1.py --origem C:\copia\meu-dinheiro.db --destino C:\copia\meu-dinheiro-v2.db
   py -m api --banco C:\copia\meu-dinheiro-v2.db
   ```
4. Confira o painel. Se estiver tudo certo, mova o arquivo novo para
   `dados/meu-dinheiro-v2.db` (é o que `py -m api` abre sem `--banco`).

O script abre a origem só para leitura, nunca sobrescreve o destino e mostra o
que precisou ajustar (por exemplo, meta com valor guardado sem aporte vira um
aporte "sem conta"). Para desfazer, apague o arquivo novo: a origem não muda.

## Login e visitante (API v2 em MODO=demo)

A API v2 tem dois modos, escolhidos pela variável `MODO` (no `.env` ou no ambiente):

| | `MODO=local` (padrão) | `MODO=demo` |
|---|---|---|
| Para quê | o seu uso pessoal | mostrar o projeto com servidor de verdade |
| Usuários | um só (o "local"), sem login | cada pessoa com email e senha, ou visitante |
| Onde escuta | só `localhost` | o que `HOSTS_PERMITIDOS` disser (no Docker, `localhost:8000`) |
| Sincronização | Pluggy, com `dados/pluggy.json` | "Banco Exemplo" inventado (a Pluggy nunca é chamada) |
| Proteções a mais | | limite de pedidos por IP, CORS só para `CORS_ORIGENS` |

![Entrar como visitante e criar conta](docs/login-visitante.gif)

No `MODO=demo`:

- Toda rota `/api` pede o cabeçalho `Authorization: Bearer <token>` e só enxerga os
  dados do dono do token. Um id de outra pessoa responde como se não existisse (404).
  As tabelas têm `usuario_id` (migração `0002`), e categorias, configuração e o id
  da sincronização são separados por usuário.
- **Criar conta** (`POST /api/auth/cadastro`) e **Entrar** (`POST /api/auth/entrar`):
  senha com argon2id (nunca em texto), token JWT de `JWT_MINUTOS` (60). Email ou senha
  errados dão a mesma resposta, para não revelar quem tem conta.
- **Entrar como visitante** (`POST /api/auth/visitante`): cria um usuário sem cadastro,
  com os mesmos dados fictícios da demo do navegador (trazidos para o mês atual), que
  vale 24 horas. A cada 30 minutos a API apaga os visitantes vencidos e, junto, tudo
  o que eles criaram. Há um teto de 200 visitantes ativos.
- Limites por IP: 240 pedidos por minuto nas rotas `/api`, 10 tentativas de entrar por
  minuto e 10 visitantes por hora (resposta 429 com `Retry-After`).
- `JWT_SEGREDO` é obrigatório e fica só no `.env`: sem ele (ou com o valor de exemplo)
  a API não sobe.

### Subir com Docker (API + PostgreSQL)

```
cp .env.example .env        # no Windows: copy .env.example .env
# edite o .env: troque JWT_SEGREDO (py -c "import secrets; print(secrets.token_urlsafe(48))") e POSTGRES_SENHA
docker compose up
```

Abra http://localhost:8000 (a documentação da API fica em http://localhost:8000/docs,
com o botão **Authorize** para colar o token). O compose sobe um PostgreSQL 16 e a
API em `MODO=demo`, só para este computador (`127.0.0.1:8000`). Os dados ficam no
volume `banco` do Docker; `docker compose down -v` apaga tudo. A imagem não leva
`dados/` nem `.env` (veja `.dockerignore`), e o seu uso pessoal não muda.

Sem Docker, o mesmo modo roda direto: `MODO=demo` e `JWT_SEGREDO` no `.env` e `py -m api`.

## Sincronizar com os bancos (Pluggy / Open Finance)

O painel pode puxar sozinho o saldo das contas, o limite dos cartões e as
transações, pelo Open Finance Brasil. Quem faz a ponte é a **Pluggy**: o
caminho gratuito é o conector **Meu Pluggy**, para usar com as suas próprias contas.

**Configurar (uma vez só):**

1. Crie uma conta em https://dashboard.pluggy.ai. O período de teste dura 15
   dias: **conecte todos os seus bancos dentro dele**, porque depois a conexão
   continua funcionando mas não dá para incluir bancos novos.
2. Em https://meu.pluggy.ai, entre e conecte cada banco (o consentimento é dado
   no app do próprio banco; a Pluggy não vê sua senha).
3. No dashboard, crie uma aplicação de desenvolvimento, adicione o conector
   **MeuPluggy** à lista de conectores dela e copie o **Client ID** e o
   **Client Secret**. Passo a passo da Pluggy: https://github.com/pluggyai/meu-pluggy
4. Abra o app de demonstração da sua aplicação, conecte o MeuPluggy e copie o
   **Item ID** de cada banco (menu de três pontos).
5. Copie `backend/pluggy.exemplo.json` para `dados/pluggy.json` e preencha.
   `itemIds` é uma lista: um Item ID por banco. `diasIniciais` é quanto
   histórico buscar na primeira vez (padrão 90, máximo 365).
6. Rode o servidor e clique em **Sincronizar** na tela Contas bancárias.

**Como funciona:**

- Na primeira vez, cada conta e cartão do banco vira uma conta/cartão novo no
  painel (com o selo "banco"). Depois só saldo e limite são atualizados; nome,
  fechamento e vencimento ficam como você deixar.
- O saldo das contas sincronizadas é o do banco. Por isso transação vinda do
  banco não mexe no saldo, e um ajuste à mão nessas contas volta a ser o do
  extrato na próxima sincronização.
- Cada transação entra uma vez só. Das que vieram do banco você pode mudar
  título e categoria; se apagar uma, ela não volta.
- Ficam de fora: transações pendentes, pagamento de fatura (a compra já foi
  contada no cartão), transferências entre contas suas, aplicação automática e
  estornos no cartão.
- A Pluggy atualiza os dados uma vez por dia. Cada sincronização relê os
  últimos 15 dias para pegar lançamentos atrasados.
- O consentimento do Open Finance expira de tempos em tempos; quando isso
  acontecer o painel avisa para renovar em meu.pluggy.ai.
- O `clientSecret` fica só em `dados/pluggy.json`: o navegador nunca recebe a
  credencial e a pasta `dados/` não é servida nem vai para o Git.

## Modo demonstração

A versão publicada no GitHub Pages não tem servidor. Quando o painel abre num
endereço `*.github.io` (ou em qualquer endereço com `?demo=1`, por exemplo
http://localhost:8080/?demo=1), ele entra no modo demonstração:

- Não tem login: o visitante abre o link e já cai no painel.
- O banco é um **SQLite de verdade rodando no navegador**: o
  [sql.js](https://sql.js.org) (SQLite compilado para WebAssembly, baixado do
  jsDelivr) cria as tabelas com o **mesmo SQL que o Alembic cria para a API v2**
  (`migrations/`), com as mesmas restrições (CHECK, chaves estrangeiras, UNIQUE).
- `js/data/demo.js` responde às mesmas chamadas da API, com as **mesmas regras e
  mensagens de erro** de `api/servicos.py` e `api/esquemas.py` (centavos inteiros,
  saldo inicial separado, meta somando os aportes, confirmação ao apagar meta com
  dinheiro guardado). `tests/paridade-demo.mjs` confere isso com milhares de
  pedidos aleatórios nas duas.
- Os dados são fictícios: dois anos de movimento gerados por `scripts/seed.py --v2`
  e guardados em `js/data/demo-dados.js` junto com o esquema (`py scripts/gerar_demo.py`
  recria o arquivo). As datas andam em meses inteiros para que o último mês dos
  dados seja sempre o mês em que a página abre, então os gráficos nunca ficam vazios.
- Cada visitante tem o próprio banco, salvo só no navegador dele (o arquivo SQLite
  vai para o localStorage depois de cada alteração). A faixa "Demo" no topo avisa
  que os dados são fictícios e tem o botão **Restaurar dados de exemplo**.
- A sincronização usa um "Banco Exemplo" inventado: nada sai do navegador.
- Nenhum dado real, banco pessoal ou credencial vai para a demonstração: ela
  nem tenta falar com `/api`. No modo pessoal (localhost) nada disso muda, e o
  sql.js nem é baixado.

Para publicar: Settings > Pages > Deploy from a branch > `main` / `(root)`.
O arquivo `.nojekyll` faz o GitHub entregar os arquivos como estão.

## Testes

Os testes ficam em `tests/` e nunca tocam no seu `dados/meu-dinheiro.db`: cada
teste cria um banco temporário, e uma trava no `tests/conftest.py` faz o teste
falhar se o backend chegar a apontar para `dados/`. O relatório do último teste
de estresse e da rodada completa está em [tests/RELATORIO.md](tests/RELATORIO.md).

A v1 só usa a biblioteca padrão do Python; a v2 e os testes precisam dos pacotes
de `requirements-dev.txt`. **A mesma suíte roda contra as duas versões**: os testes
que recebem a fixture `api` aparecem duas vezes, `[v1]` e `[v2]`.

```
py -m pip install -r requirements-dev.txt
py -m pytest                       # tudo (≈ 40 s)
py -m pytest -m "not lento"        # pula concorrência e volume
py -m pytest --cov=api --cov=backend --cov=scripts    # com cobertura
```

| Arquivo | O que cobre |
|---|---|
| `test_contas_e_transacoes.py` | saldo, estorno ao apagar, edição, centavos, saldo negativo |
| `test_cartoes.py` | limite usado, compra acima do limite, receita no cartão |
| `test_metas_e_listas.py` | aportes, alvo, devolução ao apagar meta, compras planejadas, lista rápida |
| `test_estado_e_validacoes.py` | `GET /api/estado` e 25 entradas inválidas recusadas sem mudar nada |
| `test_concorrencia.py` | threads: estorno duplo, limite estourado, aportes e `database is locked` |
| `test_migracao.py` | rota única de migração do localStorage antigo |
| `test_seed.py` | o seed é reproduzível, coerente e nunca grava em `dados/` |
| `test_servidor.py` | servidor HTTP da v1 de verdade: arquivos privados, Host/Origin, corpo, volume, Pluggy falsa |
| `test_http_v2.py` | as mesmas proteções HTTP na v2, Swagger e OpenAPI |
| `test_paridade_v1_v2.py` | 3.000 pedidos aleatórios nas duas versões: mesmas respostas e mesmo estado |
| `test_paridade_demo.py` | roda `paridade-demo.mjs`: a demo do navegador responde igual à API v2 (precisa de Node e sql.js; marcado como lento) |
| `test_demo_dados.py` | os dados da demo estão em dia com o seed, as datas deslocadas continuam coerentes e o banco abre no sql.js |
| `test_migracao_v1_v2.py` | script de migração do banco antigo e Alembic subindo e descendo |
| `test_pagamento_fatura.py` | pagar e desfazer a fatura, compras de fatura já paga, pedidos simultâneos e a migração `0003`, na v1 e na v2 |
| `test_migracao_0002.py` | migração multiusuário: leva tudo para o usuário local, volta igual, preserva os ids e bate com os modelos |
| `test_autenticacao.py` | MODO=demo: login, token vencido ou falso, isolamento entre usuários, visitante e limpeza, limites, CORS |
| `test_sincronizacao.py` | gravação da sincronização com os bancos nas duas versões |
| `test_analytics.py` | ETL e esquema estrela, consultas SQL (DuckDB e PostgreSQL), previsão, fluxo do Prefect e painel |
| `test_caixa_preta.py` | valores limite, partições e tabela de decisão, só por HTTP, na v1, na v2 e na v2 com login |
| `test_caixa_branca.py` | caminhos do código sem teste: configuração, linha de comando e middleware HTTP |
| `test_propriedades.py` | Hypothesis: dinheiro em centavos e corpos aleatórios nas rotas, sem nenhum erro 500 |
| `test_ferramentas_ci.py` | trava que recusa `dados/`, bancos e `.env` no git; selo de cobertura |

Para rodar a v2 também no PostgreSQL, aponte `MD_TESTE_POSTGRES` para um banco de
administração (cada teste cria e apaga o seu):
`MD_TESTE_POSTGRES=postgresql+psycopg://postgres@localhost/postgres py -m pytest`.

Testes marcados como `xfail` descrevem regras que ainda não existem e que o
[PLANO.md](PLANO.md) resolve nas próximas fases; quando uma delas for feita, o
teste passa e o pytest avisa para tirar a marcação.

Sem pytest, o teste do servidor também roda só com o Python:
`py -m unittest discover -s tests -p "test_servidor.py"`.
Com Node (fora do seu PC, por exemplo no CI), depois de `npm ci` (o `package.json`
só tem as bibliotecas dos testes; o painel continua sem build):

```
npm run css                              # CSS do Tailwind para o teste sem internet
TAILWIND_CSS=node_modules/.tw.css npm run e2e
node tests/paridade-demo.mjs 4000        # demo (sql.js) x API v2 com pedidos aleatórios
node tests/paridade-demo.mjs 4000 1 --seed   # o mesmo, começando dos dados da demo
node tests/e2e-navegador.mjs             # navegador automático (precisa de playwright-core)
API=v2 node tests/e2e-navegador.mjs      # o mesmo, com o modo pessoal na API v2
node tests/fumaca-demo.mjs URL           # abre a demo com os CDNs reais
python tests/estresse_http.py            # muitos clientes ao mesmo tempo (só Python)
python tests/mutacao.py                  # planta erros e confere se os testes pegam (só Python)
```

## Analytics (dados)

A pasta [analytics/](analytics/README.md) é a parte de engenharia e análise de dados, sempre
com dados **fictícios** do seed: ETL em pandas para um esquema estrela (`dw`) em PostgreSQL,
Parquet ou DuckDB; orquestração com **Prefect** (retry, logs, execução diária); 8 consultas SQL
com CTEs e funções de janela em `analytics/sql/`; previsão de gastos com backtest; e um painel
**Streamlit**. Tudo sobe com `docker compose -f analytics/docker-compose.yml up --build`, e um
workflow diário do GitHub Actions publica o resultado no branch `analytics-publicado`, que é de onde o
[painel publicado](https://meu-dinheiro-painel.streamlit.app/) lê.

<img src="docs/analytics-painel.png" alt="Painel do Meu Dinheiro Analytics" width="70%">

## CI e qualidade

Todo push e pull request roda o [workflow de CI](.github/workflows/ci.yml) no GitHub Actions:

| Etapa | O que faz |
|---|---|
| `lint` | `ruff check .` (regras em `ruff.toml`) e `scripts/checar_dados.py`, que reprova se o git rastrear algo em `dados/`, um banco SQLite ou um `.env` |
| `testes` | a suíte inteira no SQLite (v1 e v2) com cobertura e a v2 de novo num PostgreSQL 16 |
| `compatibilidade` | a suíte no Windows e no Python 3.11 e 3.13 |
| `navegador` | paridade da demo (sql.js) com a API v2, o teste no Chrome (com acessibilidade), com o servidor v1 e com a API v2, e a demo com os CDNs reais |
| `docker` | `docker compose build` e `up`, e confere que a API pede login e que o visitante entra |
| `analytics` | sobe o `docker compose` do Analytics e confere que o primeiro ETL carregou o warehouse, que o Prefect registrou a execução e que o painel responde |
| `pages` | só na `main`: espera o GitHub Pages publicar e confere que a demo no ar é esta versão e abre sem erros |
| `selo` | só na `main`: grava o selo de cobertura no branch `selos` (é o selo lá em cima) |

A demo do GitHub Pages continua sendo publicada direto da `main`: o merge na `main`
publica a demo, e o CI é o que garante que só chega lá o que passou nos testes.

Ganchos de commit (opcional, no seu PC): `py -m pip install pre-commit` e
`pre-commit install`. A cada commit eles rodam o ruff e a mesma trava de `dados/`.

## Dados fictícios (seed)

```
py -m pip install -r requirements-dev.txt
py scripts/seed.py --saida C:\temp\demo.db                  # 3 anos de dados, semente 42
py scripts/seed.py --saida C:\temp\demo.db --semente 7 --anos 2 --hoje 2026-12-21 --json C:\temp\demo.json --forcar
py scripts/seed.py --saida C:\temp\demo-v2.db --v2           # no formato da API v2
```

Gera contas, cartões, categorias, 2 a 3 anos de transações, metas com aportes,
compras planejadas e lista rápida, com saldos que batem com a história. Com a
mesma semente e a mesma data o resultado é idêntico. O script se recusa a
gravar dentro de `dados/`. Para abrir o painel com esses dados sem mexer no seu
banco: `py servidor.py --banco C:\temp\demo.db` (a porta continua opcional:
`py servidor.py 9000 --banco ...`).

## Consultar o banco

O arquivo `dados/meu-dinheiro.db` abre no **DB Browser for SQLite** ou em
`py -c "import sqlite3; ..."`. Para recomeçar do zero com os dados de exemplo,
pare o servidor e apague `dados/meu-dinheiro.db`.
