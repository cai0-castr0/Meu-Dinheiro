# 0006. `MODO=local` sem login e `MODO=demo` com login e visitante

**Situação:** aceita (Fase 5B)

## Contexto
O uso pessoal não deve ganhar uma tela de senha nem mudar de comportamento. Mas uma API
pública precisa de contas separadas, limites contra abuso e uma forma de experimentar sem cadastro.

## Decisão
Um único código com dois modos, escolhidos por variável de ambiente:
- `MODO=local` (padrão): um usuário (`id 1`), sem login, igual a antes.
- `MODO=demo`: cadastro e entrada com **JWT** (HS256) e senha com **argon2id**; botão "Entrar
  como visitante" cria uma conta temporária de 24 h com os dados fictícios, apagada por uma
  limpeza periódica; limite de pedidos por IP, CORS restrito e cabeçalhos de segurança.

Todas as tabelas ganharam `usuario_id` (migração 0002), e todo acesso ao banco filtra pelo dono
da sessão. O modo demo exige um segredo de pelo menos 32 caracteres e se recusa a subir sem ele.

## Consequências
- O banco pessoal é migrado com tudo para o usuário 1; a migração volta atrás se não houver
  outros usuários.
- Testes de isolamento conferem que um usuário nunca vê nem altera dados de outro.
- No modo demo a sincronização usa só um banco fictício, nunca a Pluggy.
