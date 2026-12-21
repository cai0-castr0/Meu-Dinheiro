# 0003. Dinheiro em centavos (inteiros)

**Situação:** aceita (Fase 4)

## Contexto
A v1 guarda valores como `REAL` (ponto flutuante). Somas como `0.1 + 0.2` dão
`0.30000000000000004`, e com milhares de transações o saldo pode sair errado no último
centavo. O teste de concorrência (200 receitas de R$ 1,01) só fecha certo por causa de
arredondamentos espalhados pelo código.

## Decisão
Na v2 todo valor é guardado como **inteiro em centavos** (`BIGINT`, colunas `*_centavos`).
A conversão acontece só na borda: a API recebe e devolve reais (`13.40` ou `"13,40"`), converte
uma vez com arredondamento comercial (`api/dinheiro.py`) e calcula tudo em inteiros. O mesmo vale
para a demo no navegador e para o Analytics (`valor_centavos`, `valor_assinado_centavos`).

## Consequências
- Somas e comparações são exatas; o teste de paridade compara números sem tolerância.
- Limite de R$ 1 bilhão por valor, bem dentro do `BIGINT`.
- A migração da v1 converte cada `REAL` para centavos uma única vez, e o teste confere que o
  saldo de cada conta continua o mesmo.
