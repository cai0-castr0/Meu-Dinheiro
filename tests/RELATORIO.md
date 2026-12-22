# Relatório de testes

- [Pagamento de fatura, 22/12/2026](#pagamento-de-fatura-22122026): o que mudou depois da rodada completa.
- [Rodada completa de 22/12/2026](#rodada-completa-de-22122026): tudo o que vale para o projeto inteiro (Fases 0 a 8), antes do merge na `main`.
- [Teste de estresse de 21/12/2026](#teste-de-estresse-de-21122026): a rodada anterior, só da v1 e da demo.

# Pagamento de fatura, 22/12/2026

Branch `pagamento-fatura`. Resolve os 2 `xfail` do limite negativo (v1 e v2); restam 3, das regras que só a v2 tem.

- `test_pagamento_fatura.py`: pagar, desfazer, recusas, compras de fatura já paga (apagar, editar, mudar de cartão),
  16 pagamentos simultâneos e a migração, na v1, na v2 com SQLite e na v2 com PostgreSQL.
- Paridade demo × API v2 com as rotas novas no sorteio: 12.000 pedidos em 3 sementes, 0 diferenças. A paridade v1 × v2 também sorteia pagamentos.
- Navegador: pagar e desfazer pela tela, com clique duplo em Salvar, e axe com o formulário e o histórico abertos.
- Migração em banco sintético: criado pelo código da `main` (99845be), aberto pelo código novo, de volta ao antigo e de novo ao novo. Saldos, limites e o pagamento continuaram certos.

Limitação conhecida: apagar uma compra já paga e **depois** desfazer o pagamento deixa o limite utilizado com o valor
do pagamento, sem a compra. A ordem certa é desfazer o pagamento primeiro (está no README).

# Rodada completa de 22/12/2026

Versão testada: branch `testes-completos` (Fases 0 a 8 do [PLANO.md](../PLANO.md) mais o que esta rodada corrigiu).
Ambiente: Linux, Python 3.13, Node 22, PostgreSQL 16, Google Chrome sem janela; e o GitHub Actions
(Ubuntu com Python 3.11, 3.12 e 3.13, e Windows com Python 3.12). Só bancos temporários e dados
fictícios: `dados/` nunca é aberto, e duas travas no `conftest.py` reprovam o teste que tentar.

## Resumo

| Tipo de teste | Onde | Resultado |
|---|---|---|
| Unitários e integração (v1 e v2, SQLite) | `python -m pytest` | **530 passaram**, 3 rodadas seguidas iguais |
| Integração no PostgreSQL 16 | o mesmo, com `MD_TESTE_POSTGRES` | **536 passaram**, 2 rodadas seguidas iguais |
| Caixa branca | `test_caixa_branca.py` + cobertura por ramo | 25 testes novos; **91%** de cobertura (linhas e ramos) |
| Caixa preta | `test_caixa_preta.py` | **204 casos** por HTTP nos 3 servidores (v1, v2, v2 com login) |
| Propriedades e fuzzing | `test_propriedades.py` | **8.000 corpos aleatórios** nas rotas, nenhum erro 500 |
| Mutação | `mutacao.py` | 10 de 11 erros plantados foram pegos; o 11º não muda o comportamento |
| E2E no Chrome | `e2e-navegador.mjs` | **18 de 18** com a v1 e **18 de 18** com a v2 |
| Acessibilidade (WCAG 2.1 A e AA) | dentro do E2E, com axe-core | nenhuma violação séria nas 8 telas e no login, no computador e no celular |
| Fumaça com os CDNs reais | `fumaca-demo.mjs` | a demo abre e percorre as 8 telas sem erros |
| Estresse por HTTP | `estresse_http.py` | 40 clientes, 4.000 pedidos por servidor: saldo exato, **0** erros 5xx |
| Concorrência e volume | `test_concorrencia.py`, `test_servidor.py` | passaram, inclusive no PostgreSQL |
| Paridade demo × API v2 | `paridade-demo.mjs` | **24.000 pedidos** em 6 sementes, **0 diferenças** |
| Paridade v1 × v2 | `test_paridade_v1_v2.py` | 3.000 pedidos, mesmas respostas e mesmo estado |
| Migrações | `test_migracao*.py` | sobem e descem sem perder dados, nos dois bancos |
| Compatibilidade | CI | Windows e Python 3.11, 3.12 e 3.13 |
| Contêineres | CI | os dois `docker compose` sobem e respondem |
| Segurança | pip-audit, npm audit, bandit, histórico do git | 1 aviso sem correção disponível (abaixo) |

**O que não conta como "passou":** 5 testes são `xfail`, falhas conhecidas e registradas. Três são
regras que só a v2 tem (na v1 falham de propósito). Os outros dois são o mesmo caso, na v1 e na v2: não
existe **pagamento de fatura** do cartão, então apagar uma compra antiga, de uma fatura já zerada à mão,
deixa o limite usado negativo. A `main` já se comportava assim antes desta rodada. Os 7 testes pulados
no SQLite são os que só rodam no PostgreSQL (6) e um que só se aplica à v2.

## O que a rodada encontrou

| # | Problema | Onde | Situação |
|---|---|---|---|
| 1 | Teste que falhava às vezes: o servidor temporário do Prefect passava dos 20 s de limite para subir com a máquina ocupada | `test_analytics.py` e o workflow diário | corrigido (limite de 180 s); reproduzido com 20 processos ocupando a CPU, antes e depois |
| 2 | Outro teste que falhava às vezes: em cerca de 1% das execuções o Node trava **ao encerrar**, com o resultado já entregue | `test_demo_dados.py`, `paridade-demo.mjs` | contornado; é um bug aberto do Node ([nodejs/node#54918](https://github.com/nodejs/node/issues/54918)) e não afeta a demo no navegador |
| 3 | Textos secundários com contraste abaixo de 4,5:1 (chegava a 3,3:1) | todas as telas e o login | corrigido: os textos apagados ficaram um pouco mais claros |
| 4 | Campos e botões sem nome para leitores de tela (filtros, quantidade, marcar item, aporte) | Transações, Metas, Compras planejadas, Lista rápida | corrigido com `aria-label` |
| 5 | Itens já comprados ou marcados quase ilegíveis (linha inteira a 45% ou 55%) | Compras planejadas, Lista rápida | corrigido: só o nome fica riscado e mais apagado |
| 6 | Legenda dos gráficos ilegível com o mouse em cima de outra linha | `graficos.jsx` | corrigido; o CI pegou e o teste agora passa o mouse na legenda |
| 7 | Regras sem teste que as protegesse (formatos de data que o Python aceita, `nan`, meio centavo) | `api/esquemas.py`, `api/dinheiro.py` | o código estava certo; os testes que faltavam foram escritos |
| 8 | O teste de paridade v1 × v2 podia parar no meio, sem avisar, numa diferença proposital | `test_paridade_v1_v2.py` | corrigido; nenhuma das 6 sementes usadas parava, e 30 sementes completas (15.000 pedidos) deram 0 diferenças |

Nenhum erro de cálculo de dinheiro, perda de dados ou vazamento entre usuários apareceu.

### Como os testes instáveis foram confirmados

1. **Prefect.** Com a CPU livre passava sempre (12 rodadas). Com 20 processos disputando 4 núcleos,
   falhava com `Timed out while attempting to connect to ephemeral Prefect API server`. Com o limite
   maior, passou na mesma condição, e a suíte inteira passou com 8 processos ocupando a CPU.
2. **Node.** A mesma chamada repetida: sem a opção, travou 4 vezes em 400 e 6 em 600, sempre com a
   saída completa e idêntica. Com `--no-concurrent-recompilation`, 0 em 2.000. O fio principal fica
   esperando uma compilação que roda em outro fio.

## Detalhes por tipo

### Caixa preta
O servidor sobe de verdade e só se fala com ele por HTTP. As entradas saem de técnicas clássicas:
- **valor limite:** R$ 0,00 e 0,01; R$ 1 bilhão e um centavo a mais; título com 120 e 121 caracteres;
  anos 1899/1900 e 2100/2101; 29/02 em ano bissexto e comum; dia 0, 1, 31 e 32 no cartão; compra que
  fecha o limite do cartão no centavo exato;
- **partição de equivalência:** número, texto, vírgula, `nan`, `inf`, `true`, lista, vazio, nulo;
- **tabela de decisão:** receita ou despesa × conta ou cartão.

Os três servidores deram a mesma resposta em todos os casos. Um detalhe fixado por teste: com mais de
2 casas decimais vale o arredondamento do ponto flutuante (`1,005` vira `1,00`). O painel só manda 2 casas.

### Caixa branca e mutação
A cobertura por ramo mostrou os caminhos sem teste; os novos cobrem a leitura do `.env`, a recusa de
subir o `MODO=demo` com segredo fraco, a linha de comando e o corpo enviado em pedaços. A mutação
planta erros (trocar `>` por `>=`, afrouxar um limite, mudar o arredondamento) e confere se algum teste
reclama: na primeira rodada 5 dos 11 escaparam, e daí saíram os casos do item 7.

`api/__main__.py` aparece com 0% porque roda em outro processo, que a cobertura não mede; ele é
exercitado por `test_caixa_branca.py`.

### Estresse por HTTP
Clientes simultâneos leem, lançam, editam e apagam na mesma conta. No fim, o saldo precisa ser o
inicial mais receitas menos despesas do que sobrou, no centavo.

| Servidor | 1 cliente (uso pessoal): p50 / p95 | 40 clientes: p50 / p95 | Erros 5xx | Saldo confere |
|---|---|---|---|---|
| v1 (SQLite) | 2 ms / 2 ms | 53 ms / 6,4 s | 0 | sim |
| API v2 (SQLite) | 3 ms / 7 ms | 1,3 s / 5,4 s | 0 | sim |
| API v2 (PostgreSQL) | 3 ms / 8 ms | 359 ms / 686 ms | 0 | sim |

A espera com 40 clientes no SQLite vem da trava interna do Python (GIL): os fios disputam a cada linha
lida do banco. A mesma carga na v1 levou 133 s com 4 núcleos livres e 8,5 s presa a um núcleo só. Para
uma pessoa usando, a resposta fica em milésimos de segundo; para muita gente ao mesmo tempo, use o PostgreSQL.

### Segurança
- **Dependências:** `npm audit` sem avisos. O `pip-audit` aponta a CVE-2026-137940 no Pillow 13.0.0, que
  o Streamlit instala; ainda não há versão corrigida. Só atinge o Analytics, que não abre imagens de
  ninguém; o painel e a API não usam o Pillow. Vale atualizar quando a correção sair.
- **Análise estática (bandit):** nenhum aviso grave. Os 11 médios foram agrupados e revistos; os de SQL no
  `backend/` montam só nomes de tabela fixos no código, e todo valor vai como parâmetro.
- **Segredos e dados pessoais:** busca por padrões de chaves e tokens em todo o histórico do git, em todas
  as branches: nada além do texto de exemplo da Pluggy. Em `dados/` só existiu o `.gitkeep`.

## Como repetir

```
py -m pip install -r requirements-dev.txt -r analytics/requirements-fluxo.txt
py -m pytest                                      # tudo no SQLite
py -m pytest --cov=api --cov=backend --cov=scripts --cov=analytics --cov-branch
py tests/estresse_http.py --clientes 40 --pedidos 100
py tests/mutacao.py                               # alguns minutos; roda numa cópia do projeto
npm ci && npm run css                             # daqui para baixo precisa de Node
npm run paridade
TAILWIND_CSS=node_modules/.tw.css npm run e2e     # API=v2 para o modo pessoal com a v2
```

Rode `npm run css` de novo depois de mexer nas telas: com o CSS velho o teste de contraste não vê as
classes novas (foi assim que o item 6 passou aqui e só apareceu no CI). `MD_FUZZ_EXEMPLOS=2000` aumenta o
fuzzing, e `MD_TESTE_POSTGRES` liga os testes no PostgreSQL.

## O que não dá para testar aqui

- A sincronização com os bancos **de verdade**: precisa das suas credenciais da Pluggy, que ficam só no
  seu computador. Os testes usam uma Pluggy falsa.
- A migração do **seu** banco da v1 para a v2: foi testada em cópias sintéticas. O merge não migra nada;
  isso só acontece se você rodar `scripts/migrar_banco_v1.py`, que trabalha numa cópia.
- Leitores de tela de verdade: o axe encontra só parte dos problemas de acessibilidade.

# Teste de estresse de 21/12/2026

Versão testada: branch `claude/finalizar-demo` (sincronização Pluggy + modo demonstração).
Ambiente: Linux, Python 3.13, Node 22, Google Chrome sem janela (Playwright).
Todos os testes rodam num banco SQLite temporário; o `dados/meu-dinheiro.db` real nunca é aberto.

## Resumo

| Bateria | Arquivo | Resultado |
|---|---|---|
| Servidor (segurança, regras, concorrência, volume, Pluggy) | `test_servidor.py` | **21 de 21** passaram (≈ 11 s) |
| Paridade demonstração × servidor | `paridade-demo.mjs` | **47.000 pedidos** aleatórios em 11 sementes, **0 diferenças** |
| Navegador (modo pessoal, demonstração, celular) | `e2e-navegador.mjs` | **10 de 10** passaram |

Problemas encontrados durante o teste e já corrigidos: **5** (lista no fim).

## Como rodar

```
py -m unittest discover -s tests -v       # só precisa do Python
node tests/paridade-demo.mjs 4000 [semente] [--detalhes]
npm i playwright-core && node tests/e2e-navegador.mjs
```

O teste no navegador procura o Chrome instalado (variável `CHROME` para outro caminho).
Ele serve React e Babel a partir de `node_modules` (variável `LIBS`) para não depender
de internet; com `TAILWIND_CSS=arquivo.css` usa o CSS gerado pelo Tailwind 3 a partir das
mesmas classes, e com `FOTOS=pasta` salva capturas de todas as telas.

## 1. Servidor (`test_servidor.py`)

Sobe o servidor HTTP de verdade (o mesmo do `servidor.py`) numa porta livre e faz os pedidos
como o navegador faria.

**Proteções**
- Arquivos privados não saem: `/dados/meu-dinheiro.db`, `/backend/*.py`, `/servidor.py`,
  `/README.md`, `/.git/config`, `/tests/...` e variações com `../`, `%2e%2e`, `..%2f` e `%00`
  respondem 404; `/js/` não lista a pasta.
- `Host` diferente de localhost → 421; `Origin` de outro site (ou `null`) → 403.
- Corpo que não é JSON (415), JSON inválido, `NaN`, lista no lugar de objeto, bytes que não
  são UTF-8 (400) e corpo acima de 1 MB (413).
- Regra do projeto: não existe rota de exportar, importar, backup ou dump. A migração do
  localStorage antigo só aceita uma vez; depois é recusada para sempre (409).

**Regras de negócio**
- Vírgula nos centavos (`"13,40"`), saldo da conta sobe e desce certo ao lançar e apagar.
- Editar uma transação de conta para cartão devolve o dinheiro à conta e lança no cartão.
- Cartão recusa compra acima do limite; receita não entra em cartão.
- 17 entradas inválidas (valor 0, negativo, texto, `true`, 10 bilhões, `"nan"`, 30/02,
  data em DD/MM, ano 1800, título vazio ou com 121 caracteres, categoria errada, tipo
  inexistente, conta inexistente, `"1; DROP TABLE contas"`) são recusadas sem mudar nada.
- Injeção de SQL no nome da conta é gravada como texto comum.
- Conta com transações não pode ser apagada.
- Metas: aporte maior que o que falta aplica só o necessário; meta atingida recusa aporte;
  alvo não pode ficar abaixo do guardado; apagar devolve às contas só o que saiu delas.
- Aporte sem saldo na conta é recusado.
- Lista rápida: finalizar soma só os itens marcados, lança uma despesa e limpa a lista.

**Concorrência** (40 conexões ao mesmo tempo)
- 200 receitas de R$ 1,01 simultâneas → saldo exatamente R$ 202,00.
- 60 compras de R$ 7 simultâneas num cartão de R$ 100 → exatamente 14 aceitas (R$ 98).
- 50 aportes de R$ 70 simultâneos numa meta de R$ 1.000 → meta em R$ 1.000 e a conta perde
  exatamente R$ 1.000.

**Volume**
- 5.000 transações lançadas em paralelo; `GET /api/estado` com tudo responde em menos de 3 s
  e o saldo bate com a soma.

**Sincronização com a Pluggy** (uma Pluggy falsa roda dentro do teste)
- Autenticação, paginação de contas e de transações (cursor `next`), conta corrente e cartão.
- Transação pendente, pagamento de fatura e transferência entre contas próprias ficam de fora.
- Parcela 3/10 vai para o mês certo; horário 02:30 UTC vira o dia anterior em Brasília;
  data à meia-noite UTC mantém o dia.
- Sincronizar de novo não duplica; transação do banco só muda título e categoria, não mexe
  no saldo e, apagada, não volta; nome editado no painel é mantido e o saldo volta a ser o do banco.
- Credencial recusada pela Pluggy vira a mensagem "A Pluggy recusou..." (502).

## 2. Paridade demonstração × servidor (`paridade-demo.mjs`)

> Atualização (Fase 5A do PLANO.md): desde então a demo roda num SQLite no navegador (sql.js)
> com as regras da **API v2**, e o script compara com a API v2 (FastAPI), não mais com a v1.
> Os números desta seção são da rodada original contra a v1.

A demonstração do GitHub Pages não tem servidor: `js/data/demo.js` refaz em JavaScript as
regras do Python. Para garantir que as duas versões são a mesma coisa, o script:

1. cria um banco novo no Python e copia as tabelas para a demonstração;
2. sorteia milhares de pedidos (todas as rotas, com valores válidos e inválidos: textos com
   emoji, 120 e 121 caracteres, vírgula, `1e3`, `true`, listas, datas impossíveis, ids que não
   existem, rotas e métodos errados, sincronizações repetidas);
3. manda cada pedido para os dois e compara a resposta (status, mensagem de erro, ids) e o
   estado completo do banco depois de cada um.

Resultado: 47.000 pedidos (sementes 1 a 8 com 4.000 cada e 11 a 13 com 5.000 cada),
25.081 aceitos e 21.919 recusados, nenhuma diferença.

## 3. Navegador (`e2e-navegador.mjs`)

| Teste | Resultado |
|---|---|
| Modo pessoal: abre sem erros no console e percorre as 8 telas | ok |
| Modo pessoal: lançar transação pela tela grava no SQLite uma vez só, mesmo com clique duplo em Salvar | ok |
| Modo pessoal: nenhuma tela oferece exportar ou importar | ok |
| Modo pessoal: com o servidor desligado aparece a tela "Não foi possível falar com o servidor" | ok |
| Demo: abre como no GitHub Pages (só arquivos estáticos), mostra a faixa "Demo" e percorre as 8 telas | ok |
| Demo: o que muda continua depois de recarregar; "Restaurar dados de exemplo" volta ao começo | ok |
| Demo: a sincronização com o banco fictício traz transações na 1ª vez e nenhuma na 2ª | ok |
| Demo: nenhum pedido vai para `/api` nem para outro site além das bibliotecas (React, Babel, Tailwind, fonte) | ok |
| Demo no celular (390 px): o menu abre e troca de tela | ok |
| Fotos das 8 telas no computador (1366 px) e no celular (390 px), sem nenhuma tela mais larga que o aparelho | ok |

## Problemas encontrados e corrigidos

1. **Conexões recusadas com muitos pedidos ao mesmo tempo** (`backend/rotas.py`, `servidor.py`).
   A fila de conexões do servidor era a padrão do Python (5). Com 40 pedidos simultâneos o
   sistema recusava os que sobravam ("Connection reset"). Agora o servidor usa a classe
   `Servidor`, com fila de 128.
2. **Vencimento e fechamento do cartão um dia antes** (`backend/pluggy.py`). Datas que a Pluggy
   manda à meia-noite UTC (ex.: vencimento `2027-01-05T00:00:00Z`) eram convertidas para o
   horário de Brasília e caíam no dia 4. Meia-noite UTC agora é tratada como data sem hora.
3. **Cada sincronização gastava ids de transação** (`backend/sincronizacao.py`). O
   `INSERT OR IGNORE` de uma transação que já existia não gravava nada, mas o AUTOINCREMENT do
   SQLite pulava um número a cada vez. Agora a transação já existente é pulada antes do INSERT.
4. **Página rolando para o lado no celular** em Cartões e Orçamento
   (`js/components/graficos.jsx`). A tabela escondida dos leitores de tela (`sr-only`) não
   respeitava a largura de 1 px e alargava a página para 423 e 481 px. Ela agora fica dentro de
   um `div` `sr-only`.
5. **Lista de contas apertada no celular** (`js/screens/02-Contas.jsx`). O nome da conta virava
   "Conta Dig..." e o resumo do mês quebrava em três linhas. No celular o ícone some, o resumo
   fica numa linha só e o saldo nunca encolhe.

Também confirmado na documentação da Pluggy: a ordem das categorias que o mapeamento usa
(05 Transfers e 19 Transportation batem); foi incluída a 21 (Leisure → Lazer).

## O que não dá para testar aqui

- A sincronização com os bancos **de verdade** precisa das suas credenciais da Pluggy
  (`dados/pluggy.json`), que ficam só no seu computador. O teste usa uma Pluggy falsa com
  respostas no formato da documentação oficial.
- O Windows não foi testado nesta rodada; desde 22/12/2026 a suíte também roda no Windows, no CI.
