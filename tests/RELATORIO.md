# Relatório do teste de estresse — 21/12/2026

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
- No Windows, os testes do servidor só usam a biblioteca padrão e devem rodar igual com
  `py -m unittest discover -s tests -v`.
