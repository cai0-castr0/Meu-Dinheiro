# 0002. Dois adaptadores no front: API e demo no navegador

**Situação:** aceita (Fases 3 e 5A)

## Contexto
O mesmo painel precisa funcionar em dois lugares: no computador do Caio, falando com o servidor
Python e o banco real, e no GitHub Pages, que só serve arquivos estáticos. Espalhar `if (demo)`
pelas telas deixaria as duas versões divergirem sem ninguém perceber.

## Decisão
As telas só conhecem uma interface, `api` (`js/data/api.js`), com as mesmas rotas e respostas
JSON. Por baixo há dois adaptadores:
- **HTTP**: `fetch` para o servidor (v1 ou API v2), com o token quando há login;
- **demo**: `js/data/demo.js`, que atende as mesmas rotas dentro do navegador, sobre um SQLite
  (sql.js) criado com o esquema do Alembic.

O adaptador é escolhido na carga da página (`*.github.io` ou `?demo=1` → demo).

## Consequências
- As telas não sabem em que modo estão, a não ser pela faixa "Demo".
- Toda regra de negócio nova precisa ir também para `demo.js`. Para isso não depender de
  memória, `tests/paridade-demo.mjs` manda milhares de pedidos aleatórios para a demo e para a
  API v2 e compara cada resposta e o banco inteiro; roda no CI a cada push.
- O esquema da demo vem do Alembic (`scripts/gerar_demo.py`), e um teste reprova se ele ficar
  desatualizado.
