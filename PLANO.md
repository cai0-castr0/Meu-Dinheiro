# Plano de evolução: Meu Dinheiro (projeto de portfólio)

> Arquivo de instruções para o Claude Code. Leia tudo antes de agir.

## 1. Como trabalhar com este plano

1. Comece **sempre** pela Fase 0. Este plano parte de premissas (seção 3) que precisam ser confirmadas lendo o código. Se o código contradisser o plano, **o código vence**: me avise e proponha o ajuste antes de seguir.
2. Execute **uma fase por vez**. Ao final de cada fase: rode os testes, resuma o que mudou em poucas linhas, liste o que ficou pendente e **pare para eu revisar**.
3. Trabalhe em branches (`fase-N-descricao`). A `main` só recebe código com testes passando.
4. Marque os itens `[ ]` como `[x]` neste arquivo ao concluí-los.
5. Em caso de dúvida de decisão (seção 5), pergunte. Não escolha em silêncio.

## 2. Regras invioláveis

1. **Nunca ler, alterar, mover, apagar ou commitar nada em `dados/`** (inclui `dados/meu-dinheiro.db`). Testes e scripts usam bancos temporários ou dados sintéticos.
2. **Nenhum dado real** em fixtures, logs, prints, README, issues ou mensagens de commit.
3. O **uso pessoal local** (com meus dados reais) precisa continuar funcionando em todo commit da `main`.
4. A **demo do GitHub Pages** precisa continuar no ar. Mudança que possa afetá-la só entra depois de testada.
5. Antes de qualquer migração de esquema, eu faço backup manual do meu banco pessoal. Toda migração precisa ser reversível e testada numa cópia sintética.
6. Segredos só em `.env` (nunca commitado). Manter `.env.example` atualizado.
7. Commits pequenos, no padrão `feat:`, `fix:`, `test:`, `docs:`, `chore:`.
8. **Custo zero.** Nenhum serviço que exija cartão de crédito ou que cobre após um período de teste. Se algo precisar disso, parar e me perguntar.

## 3. Estado atual (conhecido) e premissas a confirmar

**Conhecido** (vem do relatório "Teste de estresse do Meu Dinheiro", 18/12/2026):

- Back-end em Python com servidor HTTP próprio: `servidor.py`, `backend/repositorio.py`, `backend/rotas.py`, `backend/banco.py`. Banco SQLite em `dados/meu-dinheiro.db`.
- Front-end em React com arquivos `js/*.jsx` (ex.: `04-Transacoes.jsx`, `07-ComprasPlanejadas.jsx`), `index.html` e `css/`.
- Entidades: contas, cartões (com limite usado), transações, categorias, metas com aportes, compras planejadas, lista rápida e um estado consolidado em `GET /api/estado`.
- Existe uma rota de migração a partir do `localStorage` (`POST /api/migracao/localstorage`).
- O relatório listou 23 problemas. A tabela da seção 7 diz em que fase cada um é resolvido.

**Premissas a confirmar na Fase 0:**

- [x] A demo do GitHub Pages é **estática, sem back-end** (provavelmente rodando sobre `localStorage` com dados fictícios). Confirmar como ela funciona hoje.
- [x] O front-end **não tem etapa de build** (JSX carregado direto no navegador). Confirmar.
- [x] Como os valores monetários são guardados (float, inteiro em centavos, texto) e como o saldo é calculado.
- [x] Qual é a porta padrão (o relatório cita 8000 e 8080) e como o app é iniciado no uso pessoal.

### 3.1 O que a Fase 0 encontrou no código (21/12/2026, `main` em `8d8c8bd`)

**O código contradiz o plano em um ponto grande:** os 23 problemas do relatório de 18/12 **já foram corrigidos** no commit `a7a8151` ("Corrige os 23 bugs do teste de estresse"), e um segundo teste de estresse em 21/12 (`tests/RELATORIO.md`) passou: 21 de 21 testes do servidor, 47.000 pedidos de paridade demo × servidor sem diferença, 10 de 10 testes no navegador. Já existem:

- `BEGIN IMMEDIATE`, modo WAL, `timeout`/`busy_timeout` de 30 s e leitura dentro da transação (`backend/banco.py`): itens 1, 2 e 8.
- Conferência de `Host` (421) e `Origin` (403), corpo só JSON (415) e até 1 MB (413), sem listagem de pasta, `%00` tratado (`backend/rotas.py`): itens 7, 19, 20, 21.
- Recusa de `NaN`/`Infinity`, valores acima de R$ 1 bilhão, datas inválidas, textos longos, categoria × tipo (`backend/repositorio.py`): itens 3, 4, 9, 10, 17, 18.
- Migração do `localStorage` aceita uma vez só e recusa depois (409); migração vazia não apaga mais: item 16.
- Saldo negativo com sinal e em vermelho, filtro "Todo o período", data local em `todayISO()`, erros em vermelho, formulários que só fecham após gravar, tela de erro e README com a porta 8080: itens 5, 6, 15, 22, 23.
- Metas: apagar devolve os aportes às contas, aporte não passa do alvo nem do saldo da conta, alvo não fica abaixo do guardado: itens 11, 12 e 14 (ao menos em parte).

O que **não** existe ainda e continua válido no plano: saldo inicial separado das transações (item 13 / D5), dinheiro sem float (D4), `pytest`, seed com Faker, CI, FastAPI, ORM, Alembic, PostgreSQL, autenticação.

**Estrutura real:**

```
servidor.py                 inicia o servidor (porta 8080 por padrão; outra: py servidor.py 9000)
backend/banco.py            conexão SQLite, transações, cria o banco em dados/
backend/esquema.sql         tabelas (contas, cartoes, categorias, transacoes, metas, aportes,
                            compras_planejadas, lista_rapida, sincronizacoes, config...)
backend/dados_iniciais.sql  dados de exemplo gravados só no primeiro uso (fictícios)
backend/repositorio.py      regras de negócio e validações
backend/rotas.py            rotas /api/*, segurança HTTP, arquivos estáticos; rotas.atender() = API sem HTTP
backend/pluggy.py, sincronizacao.py   sincronização Open Finance via Pluggy (credenciais em dados/pluggy.json)
index.html, css/, js/core, js/components, js/screens, js/app.jsx   front-end
js/data/api.js              camada de dados: chama /api ou, no modo demo, js/data/demo.js
js/data/demo.js             "servidor" em JavaScript com as mesmas regras, sobre localStorage
tests/                     unittest (test_servidor.py), paridade demo × servidor (Node), e2e (Playwright)
docs/                       capturas de tela
```

**Respostas às premissas:**

- **Demo do Pages:** é estática, sem back-end. O Pages publica a `main` a partir da raiz. Em `js/data/api.js`, se `MODO_DEMO` estiver ligado (endereço `*.github.io` ou `?demo=1`), cada chamada vai para `demoRequisicao()` em `js/data/demo.js`, que reimplementa em JavaScript as regras de `repositorio.py` e `sincronizacao.py` e guarda um banco fictício no `localStorage` (chave `meuDinheiroDemo_v1`), com datas relativas a hoje e botão "Restaurar dados de exemplo". Nada vai para `/api`. A paridade com o Python é conferida por `tests/paridade-demo.mjs`.
- **Build:** não há. React 18.2, ReactDOM e Babel standalone 7.24.7 vêm de CDN (cdnjs) e o JSX é compilado no navegador; Tailwind também via CDN (`cdn.tailwindcss.com`). A ordem das tags `<script>` no `index.html` importa (escopo global).
- **Dinheiro:** `REAL` (float) arredondado a 2 casas (`round(..., 2)` no SQL e no Python). O saldo da conta é uma **coluna armazenada** (`contas.saldo`), alterada a cada transação, edição, exclusão e aporte (`_aplicar_no_saldo`). Não há saldo inicial separado: editar a conta sobrescreve o saldo. Limite usado do cartão segue a mesma lógica (`cartoes.limite_usado`).
- **Porta:** 8080. Uso pessoal: `py servidor.py` na pasta do projeto e abrir `http://localhost:8080` (escuta só em `127.0.0.1`). O README e a tela de erro já citam 8080.

**Histórico do git:** `git log --all --stat -- dados/` saiu **vazio** em todas as branches do GitHub (main, claude/*). Nenhum arquivo `.db`, `.sqlite`, `.env` ou `pluggy.json` aparece em nenhum commit. Os únicos arquivos com "dados" no nome são `backend/dados_iniciais.sql` e o antigo `js/data/dados-iniciais.js`, ambos com dados de exemplo fictícios.

**Dependências:**

| Parte | O quê | Versão |
|---|---|---|
| Back-end | Python, **só biblioteca padrão** (`sqlite3`, `http.server`, `json`, `urllib`...) | testado com 3.13 (no PC roda com `py`) |
| Front-end | React / ReactDOM (UMD, cdnjs) | 18.2.0 |
| Front-end | Babel standalone (cdnjs) | 7.24.7 |
| Front-end | Tailwind CSS (Play CDN) | 3.x, sem versão fixa |
| Front-end | Fonte Manrope (Google Fonts) | — |
| Testes | `unittest` (Python); Node 22 + `playwright-core` só para paridade e e2e, fora do PC | — |

Não há `requirements.txt`, `package.json` nem lockfile.

## 4. Objetivo

Mostrar a recrutadores de **full stack, back-end e dados júnior** um projeto real, bem testado e documentado:

- **A.** Meu Dinheiro endurecido (bugs corrigidos, testes, CI).
- **B.** API v2 em FastAPI com PostgreSQL, autenticação e modo visitante, publicada online.
- **C.** Demo do Pages mantida, mais uma demo com a API real.
- **D.** Camada analítica (ETL, data warehouse, dashboard) alimentada por dados fictícios.
- **E.** Documentação de portfólio (README, diagramas, decisões técnicas).

> Respostas do Caio (seção 9): **demo no navegador** como principal. A API com login e visitante é obrigatória como código (roda no `docker compose up`); hospedá-la no Render + Neon fica opcional, só se o Caio decidir (Fase 5B).

## 5. Decisões de arquitetura (propostas, confirmar comigo)

- **D1. Front com camada de dados e dois adaptadores:** um sobre `localStorage` (demo do Pages) e um sobre a API HTTP. Assim há uma base de front-end só para as duas demos.
  - *Fase 0:* **já existe** na prática (`api.js` + `demo.js`), mas como um `if (MODO_DEMO)` dentro de `apiRequest`, não como dois adaptadores com interface explícita. Falta só formalizar.
- **D2. Migração do back-end rota a rota** para FastAPI, mantendo o contrato `/api/*` no começo para o front não quebrar.
- **D3. SQLAlchemy 2 + Alembic.** SQLite no uso pessoal local, PostgreSQL na nuvem.
- **D4. Dinheiro sem float:** inteiros em centavos ou `Decimal`, a depender do que existe hoje.
  - *Fase 0:* hoje é `REAL`. Proposta: **inteiro em centavos** no banco (funciona igual em SQLite, PostgreSQL e no JavaScript da demo), convertendo na migração da Fase 4.
- **D5. Saldo inicial separado das transações** (resolve o item 13 do relatório).
  - *Fase 0:* continua necessário (o saldo é coluna mutável).
- **D6. Build do front (Vite):** opcional, só se a Fase 0 mostrar que não há build e a Fase 6 pedir.
  - *Fase 0:* não há build. Sem Node no PC do Caio, a proposta é **não** adotar Vite; na Fase 6 o CI valida o front (Babel/Playwright) sem exigir Node localmente.
- **D8. Hospedagem 100% gratuita e sem cartão:** front no GitHub Pages; demo principal rodando **inteira no navegador** (SQLite em WebAssembly, sem servidor); demo opcional com a API real no plano gratuito do Render com PostgreSQL no Neon. Login e visitante existem só na API. Ver Fase 5.
  - *Caio:* demo principal no navegador; hospedar a API só se ele decidir.
- **D7. Modo de execução por configuração:** `MODO=local` (usuário único, sem login, uso pessoal) e `MODO=demo` (multiusuário, visitante, limites).

## 6. Fases

### Fase 0: Reconhecimento e higiene do repositório
- [x] Mapear a estrutura real do projeto e atualizar a seção 3 deste arquivo com o que for diferente.
- [x] Descrever como a demo do Pages funciona hoje.
- [x] Rodar `git log --all --stat -- dados/` e checar se algum dado real já foi commitado em qualquer momento. **Se houver, parar e me avisar** (é preciso limpar o histórico antes de qualquer outra coisa).
- [x] Garantir `dados/` no `.gitignore`; criar `dados/.gitkeep` e `.env.example`.
- [x] Listar dependências e versões (Python, bibliotecas, React).
- [x] Me entregar um resumo curto com as decisões da seção 5 que dependem do que foi encontrado.

**Pronto quando:** o histórico está limpo de dados reais e eu aprovei o resumo.

### Fase 1: Rede de segurança (seed e testes)
- [x] Criar `scripts/seed.py`: gera dados fictícios coerentes (contas, cartões, categorias, 2 a 3 anos de transações, metas, aportes, compras planejadas) com Faker e semente fixa, para resultados reproduzíveis.
- [x] Criar a suíte `tests/` com pytest, sempre sobre banco temporário. Cobrir o comportamento atual: saldos, limites de cartão, estorno ao apagar, metas, aportes, `GET /api/estado`.
- [x] Transformar em testes automáticos os cenários do relatório (concorrência com threads, validações, rota de migração). Os que revelam bugs entram marcados como `xfail` e viram verdes nas fases seguintes.
- [x] Documentar no README como rodar os testes.

> *Feito (21/12/2026, branch `fase-1-seed-e-testes`):* `testes/` virou `tests/`; 109 testes passam e 4 são `xfail` (itens 11, 12, 13 e o achado abaixo); cobertura de 91% em `backend/` + `scripts/`. `servidor.py --banco arquivo.db` abre um banco gerado pelo seed sem tocar em `dados/`. Trava no `conftest.py` reprova qualquer teste que aponte para `dados/`.
>
> **Achado novo:** o esquema não tem **pagamento de fatura**. O limite usado do cartão só cresce (ou é zerado à mão editando o cartão), e o dinheiro gasto no cartão nunca sai de conta nenhuma. O seed simula o pagamento no vencimento (sai da conta, fica no resumo), e um `xfail` registra o efeito colateral. Entra na Fase 4, junto com o saldo inicial (D5).

**Pronto quando:** `pytest` roda do zero e os bugs conhecidos estão cobertos por testes `xfail`.

### Fase 2: Correções críticas na stack atual
Corrige o que corrompe saldo ou derruba a tela, antes de qualquer migração (detalhes na seção 7).
- [x] Transações do banco atômicas: ler dentro da transação, `BEGIN IMMEDIATE`, `timeout`, modo WAL (itens 1, 2 e 8).
- [x] Proteger a rota de migração do `localStorage` (item 16).
- [x] Conferir `Origin`, `Host` e `Content-Type` nas escritas, e limitar o tamanho do corpo (itens 7 e 19).
- [x] Rejeitar números não finitos e datas nulas ou inválidas no servidor (itens 3 e 4).

> *Conferido (21/12/2026, branch `fase-2-conferencia`):* tudo já estava no código desde `a7a8151`; nenhuma linha de produção precisou mudar. Onde cada item é provado:
> - 1, 2, 8: `tests/test_concorrencia.py` (estorno em paralelo, limite em paralelo, 240 leituras e escritas misturadas sem 500) e `Concorrencia` em `tests/test_servidor.py`.
> - 16: `tests/test_migracao.py` (uma vez só, corpo vazio não apaga, corpo quebrado desfaz tudo).
> - 7, 19: `Protecoes.test_host_e_origem` e `Protecoes.test_corpo_invalido` em `tests/test_servidor.py` (421, 403, 415, 400, 413).
> - 3, 4: `tests/test_estado_e_validacoes.py` (data nula ou vazia, `Infinity`, `1e309`, `nan` recusados sem mudar nada).
>
> O único ajuste foi no teste de 413, que às vezes falhava com "broken pipe" (o servidor responde e fecha antes de o cliente mandar 1,1 MB); agora o teste manda só os cabeçalhos.

**Pronto quando:** os `xfail` desses itens passam a verde e o uso pessoal continua funcionando.

### Fase 3: Front-end: camada de dados e correções de tela
- [x] Extrair a camada de acesso a dados (`api.js`) com a interface comum; implementar o adaptador de API e o de `localStorage`.
- [x] Garantir que a demo do Pages passe a usar o adaptador de `localStorage` com dados do `seed` (exportado como JSON estático).
- [x] Corrigir `formatMoney` (sinal e cor para saldo negativo, item 5).
- [x] Permitir períodos maiores que 60 dias e um filtro por intervalo de datas (item 6).
- [x] Usar a data local, não UTC, em `todayISO()` (item 15).
- [x] Mensagens de erro com ícone adequado e formulário que só fecha após sucesso (item 22).
- [x] Tela de erro e README com a porta correta (item 23).

> *Feito (21/12/2026, branch `fase-3-front-dados`):*
> - `js/data/api.js`: `adaptadorHttp` (servidor Python) e `adaptadorNavegador` (`demo.js` sobre localStorage), os dois com `requisitar(metodo, caminho, corpo)`; as telas não sabem qual está em uso.
> - Demo: `scripts/gerar_demo.py` roda o seed (semente 2026, 2 anos) e grava `js/data/demo-dados.js` (um `<script>` comum, sem `fetch`, para abrir até sem servidor). `demo.js` desloca as datas para o mês atual e desfaz nos saldos o que cairia no futuro. A chave do localStorage passou para `meuDinheiroDemo_v2`, então quem já visitou recebe os dados novos.
> - Transações: opção "Escolher datas…" com campos De/Até (DD/MM/AAAA) e aviso se a inicial for depois da final.
> - Itens 5, 15, 22 e 23 já estavam feitos (`a7a8151`).
> - Testes: pytest 111 + 4 xfail; e2e no Chrome 11 de 11 (dois novos: dados do seed na demo e filtro por intervalo); paridade demo × servidor 3.000 pedidos sem diferença.

**Pronto quando:** a demo do Pages e o uso pessoal passam pelo mesmo código de front.

### Fase 4: API v2 (FastAPI, ORM e migrações)
- [x] Modelar com SQLAlchemy 2 e criar a migração inicial no Alembic, reproduzindo o esquema atual.
- [x] Migrar as rotas para FastAPI **uma a uma**, mantendo o contrato. Rodar a **mesma suíte de testes** contra a API antiga e a nova para provar paridade.
- [x] Validação com Pydantic (limites de tamanho, datas ISO, números finitos, tipo × categoria, mensagens de erro claras): itens 9, 10, 17, 18, 20 e 21.
- [x] Regras de negócio: saldo inicial separado (13), recalcular a meta a partir dos aportes (12), aviso ao apagar meta com aportes (11), política para saldo negativo por aporte (14).
- [x] Suportar SQLite (local) e PostgreSQL (nuvem) pela mesma camada.
- [x] Escrever o script de migração do meu banco pessoal antigo para o novo esquema. Ele roda **só por mim**, em cópia, com backup antes.
- [x] Gerar a documentação OpenAPI (Swagger) automaticamente.

> *Feito (21/12/2026, branch `fase-4-api-v2`):*
> - `api/`: `modelos.py` (SQLAlchemy 2), `esquemas.py` (Pydantic, mesmas mensagens da v1), `servicos.py` (regras), `main.py` (rotas FastAPI com o mesmo contrato), `seguranca.py` (Host, Origin, Content-Type, 1 MB, cabeçalhos), `db.py` (WAL + `BEGIN IMMEDIATE` no SQLite; `UPDATE ... RETURNING` e `FOR UPDATE` no PostgreSQL). `py -m api` sobe tudo; Swagger em `/docs`.
> - `migrations/` + `alembic.ini`: migração `0001` reversível (testada subindo, descendo e subindo).
> - Dinheiro em centavos `BIGINT` (D4). Saldo inicial separado (D5, item 13). Meta sem `valor_atual`: é a soma dos aportes (item 12). Apagar meta com dinheiro guardado pede `confirmar` (item 11; o painel já manda depois do clique). Item 14: aporte nunca deixa a conta negativa (mantida a regra da v1, agora documentada).
> - `scripts/migrar_banco_v1.py`: abre a origem só para leitura, nunca sobrescreve, apaga o destino se falhar no meio, relata ajustes. Testado em cópia sintética (seed), em SQLite e PostgreSQL. **Não rodei no seu banco**: isso é com você (README, "Passar o seu banco da v1 para a v2").
> - Testes: 243 passam e 5 `xfail` (a suíte inteira roda em `[v1]` e `[v2]`; os 3 `xfail` das regras novas só valem para a v1). A parte v2 também passa no PostgreSQL 16. Paridade aleatória: 15.000 pedidos em 30 sementes sem diferença (6 sementes ficam na suíte). e2e no Chrome 12 de 12 com a v1 e com a v2.
> - Diferenças de propósito entre v1 e v2: as regras novas acima; título só de espaços ao finalizar a lista rápida (v2 usa o título padrão); id inexistente + corpo inválido (v1 404, v2 400).
> - Continua pendente: **pagamento de fatura** (achado da Fase 1, `xfail` nas duas versões). Precisa de regra nova (tabela de pagamentos e tela), por isso ficou de fora. **Feito em 22/12/2026** (branch `pagamento-fatura`): tabela `pagamentos_fatura` (migração `0003`), rotas, demo e tela de Cartões.

**Pronto quando:** a suíte inteira passa na API nova, o Swagger está no ar e o uso pessoal local funciona com ela.

### Fase 5: Demos online (navegador e API opcional)
A demo do Pages roda **inteira no navegador**, então ela **não tem login nem "visitante"**: o recrutador abre o link e já cai no painel com os dados fictícios. Login e multiusuário pertencem **só à API** (5B) e são demonstrados no Docker local ou na demo opcional com servidor.

**5A. Demo no navegador (obrigatória, sem login)**
- [x] Adaptador do front que roda o banco **no navegador** (SQLite em WebAssembly, como `sqlite-wasm` ou `sql.js`), carregado com o `seed` e usando o mesmo esquema SQL da API. Custo zero, sem cold start, sem cartão, e cada visitante tem o próprio banco isolado.
- [x] Botão "Restaurar dados de exemplo" na demo, para quem quiser recomeçar.
- [x] Aviso visível de que é uma demo com dados fictícios, salvos apenas no navegador do visitante.

> **Feito (21/12/2026, branch `fase-5a-demo-sqlite`):** escolhido o `sql.js` 1.17.0 (cerca de 1 MB, servido pelo jsDelivr e baixado só no modo demo), em vez do `sqlite-wasm` oficial: a persistência do oficial (OPFS) pede *worker* e cabeçalhos COOP/COEP, que o GitHub Pages não deixa configurar, e sem ela os dois ficam iguais; o sql.js é um arquivo só e roda também no Node, o que permite o teste de paridade. `scripts/gerar_demo.py` agora gera a demo a partir do `seed --v2` e grava em `js/data/demo-dados.js` o **SQL que o Alembic criou** (CREATE TABLE/INDEX) junto com as linhas em centavos. `js/data/demo.js` foi reescrito: cria o banco com esse SQL, aplica as regras de `api/servicos.py` e `api/esquemas.py` em SQL (mesma ordem de validação e mesmas mensagens), roda cada pedido numa transação (`BEGIN`/`ROLLBACK`) e salva o arquivo SQLite no localStorage (`meuDinheiroDemo_v3`; as chaves antigas são apagadas). Erro de restrição do SQLite vira o mesmo 409 da API. Sem acesso ao sql.js, a tela diz que não conseguiu abrir a demonstração (e não manda rodar o servidor). A faixa "Demo" e o botão de restaurar já existiam e continuam.
> Testes: `tests/paridade-demo.mjs` agora compara com a **API v2** (antes era a v1) e confere que o esquema da demo é o mesmo do Alembic; 27.000 pedidos aleatórios (9 sementes, partindo dos dados iniciais e dos dados da demo) sem nenhuma diferença, com comparação exata (centavos). `tests/test_paridade_demo.py` roda isso no pytest (marcado `lento`). `tests/test_demo_dados.py` confere o deslocamento das datas em centavos e abre o banco no sql.js. Teste no navegador: 15 de 15, com dois passos novos (o que fica salvo é um arquivo SQLite com as colunas da v2 e sobrevive ao recarregar; sem sql.js aparece o aviso certo).

**5B. API com autenticação (código obrigatório; hospedagem opcional)**
- [x] Multiusuário: `usuario_id` em todas as tabelas, autenticação com JWT e senha com argon2 ou bcrypt. Fica ligado só com `MODO=demo`; no `MODO=local` continua usuário único e sem login.
- [x] Endpoint e botão **"Entrar como visitante"** (só na API): cria um usuário temporário já com dados do `seed`, que expira em 24 horas, com tarefa de limpeza.
- [x] Rate limiting, limite de corpo, CORS restrito ao domínio do Pages, cabeçalhos de segurança.
- [x] Testes automatizados de login, expiração de token, isolamento entre usuários e limpeza de visitantes.
- [x] Tudo reproduzível com `docker compose up` (API + PostgreSQL), documentado no README, com GIF mostrando o login e o modo visitante.
- [ ] **Hospedagem opcional e gratuita (só se eu decidir):** API FastAPI no plano gratuito do **Render** (sem cartão) com PostgreSQL no **Neon** (plano gratuito, sem cartão). **Não** usar o Postgres gratuito do Render (expira em 30 dias). Railway e Fly.io estão fora: não têm plano gratuito de verdade.
- [ ] Se hospedar: a API dorme após 15 minutos e leva cerca de 1 minuto para acordar, então o front mostra "acordando o servidor..." e, se não responder, volta para a demo do navegador. **Não** criar pings de "keep-alive". Nunca gravar dados em arquivo local no Render (disco efêmero), só no Neon.
- [ ] Se hospedar: o front do Pages ganha um seletor "Demo rápida (navegador)" × "Demo com servidor real".
- [x] Documentar o modo `MODO=local` × `MODO=demo` no README.

**Pronto quando:** a demo do navegador abre direto no painel sem login, e a API com login e visitante passa nos testes e sobe com `docker compose up`.

> **Feito (21/12/2026, branch `fase-5b-auth-api`):** migração `0002` (reversível) cria `usuarios` e põe `usuario_id` em todas as tabelas; o que já existia vai para o usuário 1, o "local", então o `MODO=local` segue igual e sem login. Categorias, configuração e transações ignoradas passaram a ter chave (usuario_id, chave), a categoria virou chave estrangeira composta e o `externo_id` ficou único por usuário. Como o SQLite não troca chave primária com ALTER, a migração lê as linhas, recria as tabelas e grava de volta numa transação só, preservando os contadores de id; o `downgrade` recusa se houver outros usuários. `api/servicos.py` filtra tudo pelo dono da sessão (id de outro usuário = 404). `MODO=demo`: `api/autenticacao.py` (argon2id, JWT HS256 com `JWT_SEGREDO` obrigatório de 32+ caracteres, visitante de 24 h com os dados da demo trazidos para o mês atual, limpeza a cada 30 min por ON DELETE CASCADE, teto de 200 visitantes), `api/limites.py` (janela deslizante por IP: geral, login e visitante, 429 com Retry-After), CORS só para `CORS_ORIGENS`, sincronização com o "Banco Exemplo" (a Pluggy nunca é chamada) e a rota de migração do localStorage desligada. Front: `js/components/TelaEntrar.jsx` (entrar, criar conta, entrar como visitante) e faixa com "Sair"; o token fica em localStorage e vai no Authorization. `Dockerfile`, `docker-compose.yml` (API + PostgreSQL 16, só em 127.0.0.1:8000) e `.dockerignore` (sem `dados/` nem `.env`). GIF em `docs/login-visitante.gif`.
> Testes: `tests/test_autenticacao.py` (29: login, senha com argon2, token vencido, falso, sem validade, `alg: none`, do usuário local e de usuário inexistente; isolamento em todas as rotas; visitante, expiração e limpeza sem sobrar linha; limites; CORS; cabeçalhos) e `tests/test_migracao_0002.py` (sobe e desce com dados, ids preservados, chaves por usuário, banco igual aos modelos), em SQLite e PostgreSQL. Navegador: 16 de 16, com dois passos novos de login.
> *Docker:* o `docker compose up` não rodava no meu ambiente (Docker Hub com erro 429), então ficou para o CI da Fase 6, que agora faz `docker compose build` e `up` a cada push, confere que a API pede login e que o visitante entra com os dados de exemplo (passou no GitHub Actions em 21/12/2026). Hospedagem no Render + Neon continua opcional, esperando a sua decisão.

### Fase 6: Qualidade, CI/CD e contêineres
- [x] GitHub Actions: lint (ruff), pytest com cobertura, build/validação do front, publicação automática no Pages.
- [x] `Dockerfile` e `docker-compose.yml` (API + PostgreSQL) para subir tudo com um comando.
- [x] Pre-commit com ruff e verificação que bloqueia commit de qualquer coisa dentro de `dados/`.
- [x] Badges de CI e cobertura no README.

**Pronto quando:** todo push roda os testes e o merge na `main` publica a demo.

> *Feito (21/12/2026, branch `fase-6-ci`):* `.github/workflows/ci.yml` com cinco etapas: `lint` (ruff com as regras de `ruff.toml` + `scripts/checar_dados.py`, que reprova `dados/`, bancos SQLite e `.env` no git), `testes` (suíte no SQLite com cobertura de 91% e a v2 de novo num PostgreSQL 16), `navegador` (paridade da demo com sql.js e o teste no Chrome com o servidor v1 e com a API v2; o `package.json` existe só para isso), `docker` (`docker compose build` e `up` com teste de login e visitante) e `selo` (na `main`, grava o selo de cobertura no branch `selos`). Tudo verde no GitHub Actions. `.pre-commit-config.yaml` roda o ruff e a mesma trava. Selos de CI e cobertura no topo do README.
>
> *Publicação no Pages:* mantive o Pages publicando direto da `main` (como já está), em vez de trocar para publicação pelo Actions, o que exigiria mudar a configuração do repositório. O efeito é o mesmo: o merge na `main` publica a demo, e o CI barra o que quebrar antes do merge (o ideal é ligar a proteção da `main` exigindo o CI verde, quando você quiser). Os selos só aparecem depois do primeiro merge na `main`. O lint corrigiu só estilo (imports, `raise ... from`, linhas longas); a v1 em `backend/` teve apenas imports reordenados.

### Fase 7: Meu Dinheiro Analytics (dados)
Fonte: o banco de **dados sintéticos** gerado pelo `seed`. Nunca dados reais.
- [x] Pasta `analytics/` com ETL em Python (pandas) que extrai da API ou do banco, limpa e carrega no warehouse.
- [x] Esquema estrela em um schema `dw` no PostgreSQL: `fato_transacao`, `dim_tempo`, `dim_categoria`, `dim_conta`, `dim_tipo`. Começar só com a fato e duas dimensões.
- [x] Orquestração com **Prefect** (escolha do Caio) no Docker Compose: execução diária, retry e logs. Isso roda **local**, para demonstrar a habilidade.
- [x] Versão gratuita e publicada do pipeline: um workflow agendado do **GitHub Actions** (cron) executa o mesmo ETL e grava o resultado em Parquet ou DuckDB.
- [x] Consultas SQL analíticas (window functions, CTEs) versionadas em `analytics/sql/`.
- [x] Dashboard público e gratuito em **Streamlit** (escolha do Caio; Streamlit Community Cloud, a confirmar se continua gratuito e sem cartão) lendo os dados do ETL. Gráficos: gasto por categoria, evolução mensal, receita × despesa, uso do limite dos cartões, progresso das metas.
- [x] Opcional: previsão simples de gastos do próximo mês, com métricas explicadas.
- [x] Prefect não tem hospedagem gratuita fácil para este caso: publicar prints e GIFs no README e manter o `docker compose up` como forma de reproduzir.

**Pronto quando:** `docker compose up` sobe o pipeline, o warehouse e o dashboard com dados fictícios.

> *Feito (21/12/2026, branch `fase-7-analytics`):* tudo em `analytics/` (veja `analytics/README.md`). O ETL lê o banco da API v2 gerado pelo seed (recusa `dados/`), limpa e monta o esquema estrela com as cinco tabelas pedidas (as cinco de uma vez, já que eram pequenas) mais duas fotografias do dia (`foto_cartao`, `foto_meta`) para os gráficos de cartões e metas; valores em centavos; chaves validadas antes da carga e criadas como restrições no PostgreSQL e no DuckDB. Prefect 3: tarefas com retry só para falha passageira, logs e agendamento diário às 6h de Brasília. `docker compose -f analytics/docker-compose.yml up --build` sobe warehouse, Prefect, pipeline e painel (verificado no CI, que confere o warehouse carregado e a execução registrada no Prefect). Workflow `Analytics diário` (cron) grava Parquet + DuckDB no branch `analytics-publicado` (só roda depois do merge na `main`). 8 consultas SQL com CTEs e janelas, testadas iguais no DuckDB e no PostgreSQL. Previsão com 3 métodos escolhidos por backtest (MAE/MAPE). Print do painel em `docs/analytics-painel.png`.
>
> *Painel publicado (22/12/2026):* o Caio publicou `analytics/painel.py` no Streamlit Community Cloud, em https://meu-dinheiro-painel.streamlit.app/. Conferido no ar: abre sem login, lê os Parquet do branch `analytics-publicado` e os números batem com eles. O Streamlit criou sozinho o `.devcontainer/devcontainer.json`, que só serve para abrir o projeto no Codespaces.

### Fase 8: Documentação e vitrine
- [x] README com: o que é, links das demos, GIFs, diagrama de arquitetura, stack, como rodar, como testar.
- [x] Pasta `docs/adr/` com decisões curtas (por que FastAPI, por que dois adaptadores, por que centavos, por que SQLite local e PostgreSQL na nuvem).
- [x] Seção "Bugs encontrados e como corrigi" baseada no relatório de estresse, sem dados reais.
- [x] Texto curto para a página do meu portfólio: problema, stack, desafios e resultados.

> *Feito (21/12/2026, branch `fase-8-docs`):* o README abre com a vitrine (o que é, as três demos, capturas e o GIF do login, diagrama de arquitetura em Mermaid, stack, começo rápido e a tabela "Bugs encontrados e como corrigi", tirada do relatório de estresse e do commit `a7a8151`, sem dados reais); o detalhe de cada parte continua logo abaixo. `docs/adr/` tem 7 decisões: as 4 pedidas mais a demo com sql.js, os dois modos (local e demo) e o front sem build. O texto do portfólio está em `docs/portfolio.md`.

> *Rodada completa de testes (22/12/2026, branch `testes-completos`):* antes do merge das Fases 0 a 8, a pedido do Caio, tudo foi testado de novo e entraram caixa preta, caixa branca, propriedades/fuzzing, mutação, estresse por HTTP, acessibilidade, Windows e a demo com os CDNs reais. Resultados, problemas achados e limites em `tests/RELATORIO.md`.

### Fase 9 (opcional): Segundo back-end
Só se eu pedir. Escolher entre uma API em **Spring Boot** (para vagas Java) ou um **serviço de notificações com fila** (Redis + Celery), em repositório separado.

## 7. Mapa do relatório de estresse para as fases

| Itens | Assunto | Fase | Situação na Fase 0 |
|-------|---------|------|--------------------|
| 1, 2, 8 | Concorrência: estorno duplo, cobrança duplicada, `database is locked` | 2 | já corrigido (`a7a8151`) |
| 3, 4 | Tela em branco (data nula, valor infinito) | 2 (servidor) e 4 (Pydantic) | já corrigido no servidor |
| 7, 19 | `Origin`/`Host`/`Content-Type` e tamanho do corpo | 2 | já corrigido |
| 16 | Rota de migração que apaga os dados | 2 | já corrigido |
| 5, 6, 15, 22, 23 | Sinal do saldo, período de 60 dias, data UTC, erros no formulário, porta | 3 | já corrigido; falta filtro por intervalo de datas (6) |
| 9, 10, 17, 18, 20, 21 | Validação, mensagens de erro, listagem de pasta, `%00` | 4 | já corrigido no servidor atual; refazer com Pydantic |
| 11, 12, 13, 14 | Regras de negócio de metas, saldo inicial e aportes | 4 | 11, 12, 14 em parte; 13 pendente |

## 8. Definição de pronto global

- [ ] Todos os 23 itens do relatório estão corrigidos ou têm decisão registrada em um ADR.
- [x] Suíte de testes automatizada passando no CI.
- [x] Nenhum dado real no repositório nem no histórico (`git log --all -- dados/` vazio).
- [ ] Demo do Pages, API com login (Docker; hospedada só se eu decidir) e uso pessoal local funcionando.
- [x] README e ADRs completos.

## 9. Perguntas para eu responder no início

1. Como a demo do Pages funciona hoje (dados vêm de onde)?
   R: Respondido pelo Claude na seção 3.1: `js/data/demo.js`, dados fictícios no `localStorage` do navegador.
2. Aceito que a demo com API real tenha cold start de cerca de 1 minuto (Render gratuito) ou prefiro só a demo no navegador?
   R: Demo no navegador.
3. Airflow ou Prefect para a orquestração local?
   R: Prefect.
4. Streamlit (público e gratuito) ou Metabase (só local) para o dashboard?
   R: Streamlit.
