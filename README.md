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
backend/esquema.sql         CREATE TABLE das 9 tabelas, chaves estrangeiras e índices
backend/dados_iniciais.sql  dados de exemplo gravados quando o banco é criado
backend/banco.py            conexão SQLite, transação atômica, criação do banco
backend/repositorio.py      regras de negócio e consultas SQL de cada tela
backend/rotas.py            servidor HTTP: rotas /api/... e arquivos do site
dados/meu-dinheiro.db       o banco (criado na 1ª execução, fora do Git)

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

## Consultar o banco

O arquivo `dados/meu-dinheiro.db` abre no **DB Browser for SQLite** ou em
`py -c "import sqlite3; ..."`. Para recomeçar do zero com os dados de exemplo,
pare o servidor e apague `dados/meu-dinheiro.db`.
