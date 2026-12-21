# 0005. Demo pública com SQLite no navegador (sql.js)

**Situação:** aceita (Fase 5A)

## Contexto
A demo precisa estar sempre no ar, custar zero e não pedir login. Hospedar a API grátis
(Render) traz espera de cerca de 1 minuto para acordar o servidor. A primeira demo guardava os
dados num JSON no `localStorage` e tinha as regras reescritas em JavaScript, o que não mostrava o
banco de verdade.

## Decisão
A demo roda um **SQLite compilado para WebAssembly (sql.js 1.17.0)** dentro do navegador, criado
com o mesmo esquema do Alembic e com os dados fictícios do seed. Cada pedido é uma transação
(`BEGIN`/`COMMIT`/`ROLLBACK`), e o banco é salvo no `localStorage`. O botão "Restaurar dados de
exemplo" volta ao início.

O SQLite oficial em WebAssembly foi descartado porque a gravação persistente dele (OPFS) exige
cabeçalhos COOP/COEP que o GitHub Pages não permite configurar; o sql.js também roda no Node,
o que permite o teste de paridade.

## Consequências
- Abre direto no painel, sem servidor e sem login; cada visitante tem o seu banco.
- A biblioteca vem do jsDelivr só no modo demo; sem ela, a tela explica o problema.
- O login e o visitante de 24 h existem só na API (veja a 0006).
