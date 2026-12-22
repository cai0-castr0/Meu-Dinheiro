/* ================= camada de dados =================
   Todas as leituras e gravações do painel passam por `api` (abaixo), que fala com um
   adaptador. Os dois adaptadores têm a mesma interface, requisitar(metodo, caminho, corpo),
   e devolvem as mesmas respostas e as mesmas mensagens de erro:

   - adaptadorHttp: o servidor Python (servidor.py), que guarda tudo em dados/meu-dinheiro.db.
     É o uso pessoal, em http://localhost:8080.
   - adaptadorNavegador: js/data/demo.js, que repete as regras do servidor em JavaScript
     sobre dados fictícios guardados no localStorage. É a demo do GitHub Pages (ou ?demo=1).

   As telas nunca sabem qual dos dois está em uso.

   Login: só existe quando a API roda com MODO=demo (docker compose). Aí toda rota pede um
   token; ele fica em localStorage (sessaoApi) e vai no cabeçalho Authorization. Se a API
   responder 401 com precisaEntrar, o painel mostra a tela de entrar (ErroPrecisaEntrar).
   No uso pessoal (MODO=local) e na demo do navegador não há login nenhum. */

const SESSAO_CHAVE = "meuDinheiroSessao";
const sessaoApi = {
  ler() { try { return JSON.parse(localStorage.getItem(SESSAO_CHAVE) || "null"); } catch (e) { return null; } },
  gravar(s) { try { localStorage.setItem(SESSAO_CHAVE, JSON.stringify(s)); } catch (e) { /* aba anônima cheia */ } },
  apagar() { try { localStorage.removeItem(SESSAO_CHAVE); } catch (e) {} },
};
class ErroPrecisaEntrar extends Error {}

const adaptadorHttp = {
  nome: "servidor",
  async requisitar(metodo, caminho, corpo) {
    let resposta;
    try {
      const cabecalhos = {};
      if (corpo !== undefined) cabecalhos["Content-Type"] = "application/json";
      const sessao = sessaoApi.ler();
      if (sessao && sessao.token) cabecalhos.Authorization = "Bearer " + sessao.token;
      resposta = await fetch("/api" + caminho, {
        method: metodo,
        headers: cabecalhos,
        body: corpo !== undefined ? JSON.stringify(corpo) : undefined,
      });
    } catch (e) {
      throw new Error("Sem conexão com o servidor. Ele está rodando (py servidor.py)?");
    }
    let dados = null;
    try { dados = await resposta.json(); } catch (e) { /* resposta sem JSON */ }
    if (resposta.status === 401 && dados && dados.precisaEntrar) {
      if (!caminho.startsWith("/auth/")) sessaoApi.apagar(); // token vencido ou visitante que acabou
      throw new ErroPrecisaEntrar(dados.erro);
    }
    if (!resposta.ok) throw new Error((dados && dados.erro) || "Erro " + resposta.status + " no servidor.");
    if (dados === null || typeof dados !== "object") throw new Error("O servidor mandou uma resposta que o painel não entende.");
    return dados;
  },
};

const adaptadorNavegador = {
  nome: "navegador",
  requisitar: (metodo, caminho, corpo) => demoRequisicao(metodo, caminho, corpo),
};

const adaptador = MODO_DEMO ? adaptadorNavegador : adaptadorHttp;

function apiRequest(metodo, caminho, corpo) {
  return adaptador.requisitar(metodo, caminho, corpo);
}

const api = {
  estado: () => apiRequest("GET", "/estado"),

  salvarConta: (c) => (c.id ? apiRequest("PUT", "/contas/" + c.id, c) : apiRequest("POST", "/contas", c)),
  apagarConta: (id) => apiRequest("DELETE", "/contas/" + id),

  salvarCartao: (c) => (c.id ? apiRequest("PUT", "/cartoes/" + c.id, c) : apiRequest("POST", "/cartoes", c)),
  apagarCartao: (id) => apiRequest("DELETE", "/cartoes/" + id),
  pagarFatura: (id, d) => apiRequest("POST", "/cartoes/" + id + "/pagamentos", d), // d: { valor, contaId, data }
  desfazerPagamento: (id, pagamentoId) => apiRequest("DELETE", "/cartoes/" + id + "/pagamentos/" + pagamentoId),

  atualizarLimite: (chave, limiteMensal) => apiRequest("PUT", "/categorias/" + chave, { limiteMensal }),

  criarTransacao: (t) => apiRequest("POST", "/transacoes", t),
  atualizarTransacao: (id, t) => apiRequest("PUT", "/transacoes/" + id, t),
  apagarTransacao: (id) => apiRequest("DELETE", "/transacoes/" + id),

  salvarMeta: (m) => (m.id ? apiRequest("PUT", "/metas/" + m.id, m) : apiRequest("POST", "/metas", m)),
  // confirmar: a tela já pediu confirmação no botão; a API v2 exige isso quando a meta tem dinheiro guardado
  apagarMeta: (id) => apiRequest("DELETE", "/metas/" + id, { confirmar: true }),
  aportarMeta: (id, valor, contaId) => apiRequest("POST", "/metas/" + id + "/aportes", { valor, contaId }),

  salvarPlanejada: (p) => (p.id ? apiRequest("PUT", "/compras-planejadas/" + p.id, p) : apiRequest("POST", "/compras-planejadas", p)),
  apagarPlanejada: (id) => apiRequest("DELETE", "/compras-planejadas/" + id),
  alternarPlanejada: (id) => apiRequest("POST", "/compras-planejadas/" + id + "/alternar"),

  criarRapida: (item) => apiRequest("POST", "/compras-rapidas", item),
  atualizarRapida: (id, campos) => apiRequest("PUT", "/compras-rapidas/" + id, campos),
  apagarRapida: (id) => apiRequest("DELETE", "/compras-rapidas/" + id),
  finalizarRapidas: (d) => apiRequest("POST", "/compras-rapidas/finalizar", d),

  // busca contas, cartões e transações nos bancos (Pluggy) e grava no banco local
  sincronizar: () => apiRequest("POST", "/sincronizar"),

  // login (só com a API em MODO=demo): guardam a sessão devolvida pela API
  auth: {
    entrar: (email, senha) => adaptadorHttp.requisitar("POST", "/auth/entrar", { email, senha }).then(guardarSessao),
    cadastrar: (email, senha) => adaptadorHttp.requisitar("POST", "/auth/cadastro", { email, senha }).then(guardarSessao),
    visitante: () => adaptadorHttp.requisitar("POST", "/auth/visitante").then(guardarSessao),
    sair: () => sessaoApi.apagar(),
    sessao: () => sessaoApi.ler(),
  },
};

function guardarSessao(resposta) {
  sessaoApi.gravar({ token: resposta.token, expiraEm: resposta.expiraEm, usuario: resposta.usuario });
  return resposta;
}

/* ---------- migração única dos dados que a versão antiga guardava no navegador ---------- */
const LOCALSTORAGE_ANTIGO = "meuDinheiroDB_etapa1";

async function migrarLocalStorageSePreciso(estado) {
  if (!estado.precisaMigrarLocalStorage) return false;
  let antigo = null;
  try { antigo = JSON.parse(localStorage.getItem(LOCALSTORAGE_ANTIGO) || "null"); } catch (e) { antigo = null; }
  if (antigo && Array.isArray(antigo.contas) && antigo.contas.length > 0) {
    await apiRequest("POST", "/migracao/localstorage", antigo);
    try { localStorage.removeItem(LOCALSTORAGE_ANTIGO); } catch (e) {}
    return true;
  }
  await apiRequest("POST", "/migracao/nada");
  return false;
}
