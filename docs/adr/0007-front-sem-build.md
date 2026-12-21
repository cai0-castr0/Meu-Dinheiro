# 0007. Front sem etapa de build

**Situação:** aceita (Fase 0, revista na Fase 6)

## Contexto
O front é React 18 com JSX compilado no navegador (Babel standalone) e Tailwind pelo CDN. Não
há Node no computador do Caio. Um build (Vite) deixaria a carga mais rápida, mas exigiria Node
para qualquer mudança.

## Decisão
Manter o front **sem build**: os arquivos de `js/` são servidos como estão, na ordem das tags
do `index.html`. A validação que um build daria fica no CI: o teste no Chrome abre o painel nos
dois modos, percorre as 8 telas e falha com qualquer erro no console.

## Consequências
- Editar e recarregar, sem ferramenta nenhuma; o mesmo `index.html` serve o uso pessoal e o Pages.
- A primeira carga compila o JSX no navegador (alguns décimos de segundo a mais).
- O `package.json` existe só para os testes do CI; o painel não depende dele.
