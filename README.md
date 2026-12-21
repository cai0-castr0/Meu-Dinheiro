# Meu Dinheiro — Painel financeiro

Painel pessoal de finanças em HTML, CSS e JavaScript (React via CDN), com os
dados guardados num banco **SQLite** de verdade, servido por um back-end
pequeno em **Python** (só biblioteca padrão, nada para instalar).

## Como abrir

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
backend/esquema.sql         CREATE TABLE das 11 tabelas, chaves estrangeiras e índices
backend/dados_iniciais.sql  dados de exemplo gravados quando o banco é criado
backend/banco.py            conexão SQLite, transação atômica, criação e atualização (migração) do banco
backend/repositorio.py      regras de negócio e consultas SQL de cada tela
backend/rotas.py            servidor HTTP: rotas /api/... e arquivos do site
backend/pluggy.py           busca contas, cartões e transações na API da Pluggy (Open Finance)
backend/sincronizacao.py    grava no banco o que veio da Pluggy (sem duplicar) e mapeia as categorias
backend/pluggy.exemplo.json modelo do arquivo de credenciais dados/pluggy.json
dados/meu-dinheiro.db       o banco (criado na 1ª execução, fora do Git)
dados/pluggy.json           suas credenciais da Pluggy (você cria; fora do Git)

index.html                  página principal: carrega bibliotecas, CSS e scripts na ordem
css/styles.css              estilos globais
js/core/icones.jsx          hooks do React (useState etc.), ícones SVG e <Icon>
js/core/categorias.js       categorias de receita, catMap, priorityStyle
js/core/helpers.js          formatMoney, formatDate, todayISO, isCurrentMonth, monthLabel,
                            parseValor (aceita vírgula), valorParaCampo, isoParaBR/brParaISO (datas DD/MM/AAAA)
js/data/api.js              chamadas à API (fetch) e migração do localStorage antigo
js/components/...           Field, ProgressBar, Toast, ModalShell, OrigemSelect, CampoValor, CampoData,
                            Sidebar, TopBar, TransactionModal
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
| PUT | `/api/categorias/chave` | muda o limite mensal do orçamento |
| POST / PUT / DELETE | `/api/transacoes[/id]` | lança, edita, apaga e ajusta saldo/limite |
| POST / PUT / DELETE | `/api/metas[/id]` | metas financeiras (apagar devolve os aportes às contas) |
| POST | `/api/metas/id/aportes` | aporte: tira da conta e soma na meta |
| POST / PUT / DELETE | `/api/compras-planejadas[/id]` | compras planejadas |
| POST | `/api/compras-planejadas/id/alternar` | marca/desmarca como comprado |
| POST / PUT / DELETE | `/api/compras-rapidas[/id]` | itens da lista rápida |
| POST | `/api/compras-rapidas/finalizar` | lança os itens marcados como uma despesa |
| POST | `/api/sincronizar` | busca os dados nos bancos (Pluggy) e grava sem duplicar |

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

## Consultar o banco

O arquivo `dados/meu-dinheiro.db` abre no **DB Browser for SQLite** ou em
`py -c "import sqlite3; ..."`. Para recomeçar do zero com os dados de exemplo,
pare o servidor e apague `dados/meu-dinheiro.db`.
