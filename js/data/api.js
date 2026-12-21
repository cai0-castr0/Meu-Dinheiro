/* ================= camada de dados =================
   Todas as leituras e gravações do painel passam por `api` (abaixo), que fala com um
   adaptador. Os dois adaptadores têm a mesma interface, requisitar(metodo, caminho, corpo),
   e devolvem as mesmas respostas e as mesmas mensagens de erro:

   - adaptadorHttp: o servidor Python (servidor.py), que guarda tudo em dados/meu-dinheiro.db.
     É o uso pessoal, em http://localhost:8080.
   - adaptadorNavegador: js/data/demo.js, que repete as regras do servidor em JavaScript
     sobre dados fictícios guardados no localStorage. É a demo do GitHub Pages (ou ?demo=1).

   As telas nunca sabem qual dos dois está em uso. */

const adaptadorHttp = {
  nome: "servidor",
  async requisitar(metodo, caminho, corpo) {
    let resposta;
    try {
      resposta = await fetch("/api" + caminho, {
        method: metodo,
        headers: corpo !== undefined ? { "Content-Type": "application/json" } : undefined,
        body: corpo !== undefined ? JSON.stringify(corpo) : undefined,
      });
    } catch (e) {
      throw new Error("Sem conexão com o servidor. Ele está rodando (py servidor.py)?");
    }
    let dados = null;
    try { dados = await resposta.json(); } catch (e) { /* resposta sem JSON */ }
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
};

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
