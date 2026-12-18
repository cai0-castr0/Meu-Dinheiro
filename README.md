# Meu Dinheiro — Painel financeiro

Painel pessoal de finanças em HTML, CSS e JavaScript (React via CDN).

## Como abrir

O código agora fica em vários arquivos, e o navegador não deixa carregá-los
com dois cliques no `index.html` (protocolo `file://`). Abra por um servidor local:

- **VS Code:** instale a extensão *Live Server*, clique com o botão direito em
  `index.html` e escolha **Open with Live Server**.
- **Ou, no terminal, dentro desta pasta:** `npx serve` (Node) ou
  `python -m http.server` (Python) e acesse o endereço mostrado.

## Estrutura

```
index.html                 página principal: carrega bibliotecas, CSS e scripts na ordem
css/styles.css             estilos globais (fonte, scrollbar, foco, animações)
js/core/icones.jsx         hooks do React (useState etc.), ícones SVG e <Icon>
js/core/categorias.js      categorias de receita/despesa, catMap, priorityStyle
js/core/helpers.js         formatMoney, formatDate, todayISO, isCurrentMonth, monthLabel
js/data/dados-iniciais.js  dados fictícios de exemplo (contas, cartões, transações...)
js/data/sql-schema.js      esquema SQL (CREATE TABLE) e geração do dump .sql
js/data/persistencia.js    localStorage (STORAGE_KEY, SAVED) e saveFile (download)
js/components/compartilhados.jsx  Field, ProgressBar, DeleteButton, Toast, ModalShell, OrigemSelect, adjustBalances
js/components/navegacao.jsx       TABS, Sidebar, TopBar
js/components/TransactionModal.jsx  modal de criar/editar transação
js/screens/01-VisaoGeral.jsx ... 08-ListaRapida.jsx  uma tela por arquivo
js/app.jsx                 componente App (estado e handlers) e render
```

A ordem das tags `<script>` no `index.html` importa: cada arquivo usa o que os
anteriores definiram.
