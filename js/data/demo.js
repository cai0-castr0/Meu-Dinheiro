/* ================= modo demonstração (sem servidor) =================
   Usado na versão publicada no GitHub Pages (ou em qualquer endereço com ?demo=1).
   Em vez de chamar a API, o painel conversa com este arquivo, que roda um banco
   SQLite de verdade dentro do navegador (sql.js, o SQLite compilado para WebAssembly).

   - O banco é criado com o mesmo SQL da API v2 (as tabelas que o Alembic cria, com as
     mesmas restrições) e carregado com os dados fictícios do seed (js/data/demo-dados.js).
   - As regras são as de api/servicos.py e api/esquemas.py, escritas em JavaScript sobre
     esse banco, com as mesmas mensagens de erro. tests/paridade-demo.mjs faz milhares de
     pedidos aleatórios na demo e na API v2 e confere se o resultado é igual.
   - Cada visitante tem o próprio banco, guardado só no navegador dele (localStorage).
     Nada é enviado para lugar nenhum, e não há login.
   - A sincronização com os bancos usa um "Banco Exemplo" inventado. */

const MODO_DEMO = (() => {
  try {
    const q = new URLSearchParams(window.location.search);
    if (q.get("demo") === "0") return false;
    return q.has("demo") || window.location.hostname.endsWith(".github.io");
  } catch (e) { return false; }
})();

const DEMO_CHAVE = "meuDinheiroDemo_v4"; // v3: banco SQLite (sql.js) com o esquema da API v2; v4: pagamentos_fatura
const DEMO_CHAVES_ANTIGAS = ["meuDinheiroDemo_v1", "meuDinheiroDemo_v2", "meuDinheiroDemo_v3"];
const SQLJS_VERSAO = "1.17.0";
const SQLJS_URL = "https://cdn.jsdelivr.net/npm/sql.js@" + SQLJS_VERSAO + "/dist/";

const Demo = (() => {
  const PRIORIDADES = ["Alta", "Média", "Baixa"];
  const VALOR_MAXIMO = 1000000000;   // R$ 1 bilhão
  const TAMANHO_TEXTO = 120;
  const ID_MAXIMO = 2 ** 31 - 1;
  // A demo tem um usuário só: o 1, o mesmo "usuário local" da API no MODO=local. Toda linha
  // nova é gravada com usuario_id 1 (as tabelas são as da API, que têm essa coluna).
  const TABELAS = ["usuarios", "configuracao", "categorias", "contas", "cartoes", "metas", "transacoes", "aportes_meta", "pagamentos_fatura",
                   "compras_planejadas", "compras_rapidas", "sincronizacoes", "transacoes_ignoradas"];

  class ErroDeNegocio extends Error {
    constructor(mensagem, status = 400) { super(mensagem); this.mensagem = mensagem; this.status = status; }
  }
  class ErroDeValidacao extends ErroDeNegocio {} // o que o Pydantic recusaria antes de chegar à regra

  let SQL = null;   // a biblioteca sql.js
  let db = null;    // o banco aberto
  let iniciando = null;

  /* ------------------------------------------------------------ utilidades */
  const doisDig = (n) => String(n).padStart(2, "0");
  const isoDe = (d) => d.getFullYear() + "-" + doisDig(d.getMonth() + 1) + "-" + doisDig(d.getDate());
  const hoje = () => isoDe(new Date());
  const agora = () => { const d = new Date(); return isoDe(d) + " " + doisDig(d.getHours()) + ":" + doisDig(d.getMinutes()) + ":" + doisDig(d.getSeconds()); };
  const tamanho = (s) => Array.from(s).length;
  const vazio = (v) => v === null || v === undefined;
  const ehObjeto = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
  const paraReais = (c) => (c === null || c === undefined ? null : c / 100);
  /* bool() do Python: [], {}, 0, "" e null são falsos; o resto é verdadeiro */
  const verdadeiro = (v) => !(vazio(v) || v === false || v === 0 || v === "" ||
    (Array.isArray(v) && v.length === 0) || (ehObjeto(v) && Object.keys(v).length === 0));
  /* 1234567 -> "R$ 12.345,67" (api/dinheiro.py) */
  function brl(centavos) {
    const a = Math.abs(centavos);
    const inteiro = String(Math.floor(a / 100)).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
    return (centavos < 0 ? "-R$ " : "R$ ") + inteiro + "," + doisDig(a % 100);
  }
  /* round(x, 2) do Python, em centavos: arredonda pelo valor exato do número e, no empate
     exato (só acontece com múltiplos de 1/8, como 0,125), para o par. */
  function centavosDe(x) {
    const a = Math.abs(x);
    let k;
    if (Number.isInteger(a * 8) && !Number.isInteger(a * 100)) { const f = Math.floor(a * 100); k = f % 2 === 0 ? f : f + 1; }
    else k = Number(a.toFixed(2).replace(".", ""));
    return x < 0 && k ? -k : k;
  }
  /* para_centavos do Python: Decimal(str(x)) * 100, arredondando meio centavo para cima */
  function paraCentavos(x) {
    const s = String(x);
    if (/e/i.test(s)) return Math.round(x * 100);
    const [i, f = ""] = s.replace("-", "").split(".");
    let c = Number(i) * 100 + Number((f + "00").slice(0, 2));
    if ((f[2] || "0") >= "5") c += 1;
    return s.startsWith("-") ? -c : c;
  }

  /* ------------------------------------------------------------ banco (SQL) */
  const param = (v) => (v === undefined ? null : v === true ? 1 : v === false ? 0 : v);
  function linhas(sql, params = []) {
    const st = db.prepare(sql);
    try {
      st.bind(params.map(param));
      const saida = [];
      while (st.step()) saida.push(st.getAsObject());
      return saida;
    } finally { st.free(); }
  }
  const uma = (sql, params) => linhas(sql, params)[0] || null;
  const valor = (sql, params) => { const l = uma(sql, params); return l ? Object.values(l)[0] : null; };
  const executar = (sql, params = []) => { db.run(sql, params.map(param)); };
  function inserir(sql, params) { executar(sql, params); return valor("SELECT last_insert_rowid() AS id"); }
  const lerConfig = (chave) => valor("SELECT valor FROM configuracao WHERE chave = ?", [chave]);
  function gravarConfig(chave, v) {
    executar("INSERT INTO configuracao (usuario_id, chave, valor) VALUES (1, ?, ?) ON CONFLICT (usuario_id, chave) DO UPDATE SET valor = excluded.valor", [chave, String(v)]);
  }

  /* --------------------------------------------------------------- validação
     Mesmas regras, na mesma ordem dos campos, de api/esquemas.py. Dinheiro vira centavos. */
  function texto(dados, campo, obrigatorio = true, maximo = TAMANHO_TEXTO) {
    let v = dados[campo];
    if (!vazio(v) && typeof v !== "string" && typeof v !== "number") throw new ErroDeValidacao(`O campo '${campo}' precisa ser um texto.`);
    v = vazio(v) ? "" : String(v).trim();
    if (obrigatorio && !v) throw new ErroDeValidacao(`O campo '${campo}' é obrigatório.`);
    if (tamanho(v) > maximo) throw new ErroDeValidacao(`O campo '${campo}' pode ter no máximo ${maximo} caracteres.`);
    return v || null;
  }
  const NUMERO = /^[+-]?(\d(_?\d)*(\.(\d(_?\d)*)?)?|\.\d(_?\d)*)([eE][+-]?\d(_?\d)*)?$/;
  function dinheiro(dados, campo, { obrigatorio = true, minimo = null } = {}) {
    const v = dados[campo];
    if (vazio(v) || (typeof v === "string" && !v.trim())) {
      if (obrigatorio) throw new ErroDeValidacao(`O campo '${campo}' é obrigatório.`);
      return null;
    }
    if (typeof v !== "string" && typeof v !== "number") throw new ErroDeValidacao(`O campo '${campo}' precisa ser um número.`);
    const s = String(v).trim().replaceAll(",", ".");
    const n = NUMERO.test(s) ? Number(s.replaceAll("_", "")) : NaN;
    if (!Number.isFinite(n)) throw new ErroDeValidacao(`O campo '${campo}' precisa ser um número.`);
    if (Math.abs(n) > VALOR_MAXIMO) throw new ErroDeValidacao(`O campo '${campo}' passa do máximo permitido (${brl(VALOR_MAXIMO * 100)}).`);
    const c = centavosDe(n);
    if (minimo !== null && c < minimo) throw new ErroDeValidacao(`O campo '${campo}' precisa ser no mínimo ${brl(minimo)}.`);
    return c;
  }
  function inteiro(dados, campo, padrao = null) {
    let v = dados[campo];
    if (vazio(v) || v === "") return padrao;
    if (typeof v === "string" && /^-?\d{1,15}$/.test(v.trim())) v = Number(v.trim());
    if (typeof v !== "number" || !Number.isInteger(v) || Math.abs(v) >= 1e15)
      throw new ErroDeValidacao(`O campo '${campo}' precisa ser um número inteiro.`);
    return v;
  }
  function data(dados, campo, obrigatorio = true) {
    const v = texto(dados, campo, obrigatorio);
    if (v === null) return null;
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(v);
    const a = m && Number(m[1]), mes = m && Number(m[2]), d = m && Number(m[3]);
    const bissexto = a % 4 === 0 && (a % 100 !== 0 || a % 400 === 0);
    const dias = [31, bissexto ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
    if (!m || a < 1 || mes < 1 || mes > 12 || d < 1 || d > dias[mes - 1]) throw new ErroDeValidacao(`Data inválida em '${campo}' (use AAAA-MM-DD).`);
    if (a < 1900 || a > 2100) throw new ErroDeValidacao(`A data em '${campo}' precisa estar entre 1900 e 2100.`);
    return v;
  }
  function prioridade(dados) {
    const p = verdadeiro(dados.prioridade) ? dados.prioridade : "Média";
    if (!PRIORIDADES.includes(p)) throw new ErroDeValidacao("Prioridade inválida.");
    return p;
  }

  /* --------------------------------------------------------------- consultas */
  function buscar(tabela, id, mensagem = "Registro não encontrado.") {
    const linha = id !== null && id > 0 && id <= ID_MAXIMO ? uma(`SELECT * FROM ${tabela} WHERE id = ?`, [id]) : null;
    if (!linha) throw new ErroDeNegocio(mensagem, 404);
    return linha;
  }
  function categoria(chave, tipo = null) {
    if (chave === null) return null;
    const c = uma("SELECT tipo FROM categorias WHERE chave = ?", [chave]);
    if (!c) throw new ErroDeNegocio("Categoria não encontrada.");
    if (tipo !== null && c.tipo !== tipo)
      throw new ErroDeNegocio(tipo === "expense" ? "Essa categoria é de receita, não de despesa." : "Essa categoria é de despesa, não de receita.");
    return chave;
  }
  function totalMetas() {
    const t = {};
    linhas("SELECT meta_id, SUM(valor_centavos) AS total FROM aportes_meta GROUP BY meta_id").forEach((l) => { t[l.meta_id] = l.total; });
    return t;
  }

  /* ----------------------------------------------------------------- leitura */
  function estado() {
    const aportes = {};
    linhas("SELECT meta_id, data, valor_centavos FROM aportes_meta ORDER BY data, id")
      .forEach((a) => { (aportes[a.meta_id] = aportes[a.meta_id] || []).push({ data: a.data, valor: paraReais(a.valor_centavos) }); });
    const pagamentos = {};
    linhas("SELECT * FROM pagamentos_fatura ORDER BY data, id").forEach((p) => {
      (pagamentos[p.cartao_id] = pagamentos[p.cartao_id] || []).push({ id: p.id, data: p.data, valor: paraReais(p.valor_centavos), contaId: p.conta_id });
    });
    const totais = totalMetas();
    const ultima = uma("SELECT * FROM sincronizacoes ORDER BY id DESC LIMIT 1");
    return {
      contas: linhas("SELECT * FROM contas ORDER BY id").map((c) => ({ id: c.id, nome: c.nome, saldo: paraReais(c.saldo_centavos),
        saldoInicial: paraReais(c.saldo_inicial_centavos), sincronizada: c.externo_id !== null })),
      cartoes: linhas("SELECT * FROM cartoes ORDER BY id").map((c) => ({ id: c.id, nome: c.nome, limiteTotal: paraReais(c.limite_total_centavos),
        limiteUsado: paraReais(c.limite_usado_centavos), fechamento: c.fechamento, vencimento: c.vencimento, sincronizada: c.externo_id !== null,
        pagamentos: pagamentos[c.id] || [] })),
      categorias: linhas("SELECT * FROM categorias WHERE tipo = 'expense' ORDER BY ordem, chave")
        .map((c) => ({ key: c.chave, label: c.nome, color: c.cor, limiteMensal: paraReais(c.limite_mensal_centavos) })),
      transacoes: linhas("SELECT * FROM transacoes ORDER BY data, id").map((t) => ({ id: t.id, titulo: t.titulo, data: t.data, categoria: t.categoria,
        tipo: t.tipo, valor: paraReais(t.valor_centavos), origemTipo: t.conta_id !== null ? "conta" : "cartao",
        origemId: t.conta_id !== null ? t.conta_id : t.cartao_id, sincronizada: t.externo_id !== null })),
      metas: linhas("SELECT * FROM metas ORDER BY id").map((m) => ({ id: m.id, titulo: m.titulo, valorAlvo: paraReais(m.valor_alvo_centavos),
        valorAtual: paraReais(totais[m.id] || 0), categoria: m.categoria, dataLimite: m.data_limite, prioridade: m.prioridade, aportes: aportes[m.id] || [] })),
      comprasPlanejadas: linhas("SELECT * FROM compras_planejadas ORDER BY id").map((p) => ({ id: p.id, nome: p.nome, categoria: p.categoria,
        valorEstimado: paraReais(p.valor_estimado_centavos), dataDesejada: p.data_desejada, prioridade: p.prioridade, comprado: !!p.comprado })),
      comprasRapidas: linhas("SELECT * FROM compras_rapidas ORDER BY id").map((q) => ({ id: q.id, nome: q.nome, quantidade: q.quantidade,
        valorReal: paraReais(q.valor_real_centavos), marcado: !!q.marcado })),
      precisaMigrarLocalStorage: lerConfig("migrado_localstorage") === null,
      sincronizacao: {
        configurada: true,
        ultima: ultima ? { quando: String(ultima.data_hora).slice(0, 19), novas: ultima.novas, avisos: ultima.avisos ? ultima.avisos.split("\n") : [] } : null,
      },
    };
  }

  /* ------------------------------------------------------------------ contas
     Saldo inicial separado das transações (item 13 / D5). */
  function salvarConta(dados, id = null) {
    const nome = texto(dados, "nome");
    const saldo = dinheiro(dados, "saldo", { obrigatorio: false });
    const saldoInicial = dinheiro(dados, "saldoInicial", { obrigatorio: false });
    if (saldo === null && saldoInicial === null) throw new ErroDeNegocio("O campo 'saldo' é obrigatório.");
    if (id === null) {
      const inicial = saldoInicial !== null ? saldoInicial : saldo;
      return inserir("INSERT INTO contas (usuario_id, nome, saldo_inicial_centavos, saldo_centavos) VALUES (1, ?, ?, ?)", [nome, inicial, inicial]);
    }
    const conta = buscar("contas", id);
    let { saldo_inicial_centavos: ini, saldo_centavos: atual } = conta;
    if (saldoInicial !== null) { atual += saldoInicial - ini; ini = saldoInicial; }
    else { ini += saldo - atual; atual = saldo; }
    executar("UPDATE contas SET nome = ?, saldo_inicial_centavos = ?, saldo_centavos = ? WHERE id = ?", [nome, ini, atual, id]);
    return id;
  }
  function apagarConta(id) {
    buscar("contas", id);
    if (valor("SELECT id FROM transacoes WHERE conta_id = ? LIMIT 1", [id]) !== null)
      throw new ErroDeNegocio("Essa conta tem transações. Apague ou mude as transações antes.", 409);
    executar("DELETE FROM contas WHERE id = ?", [id]); // aportes_meta.conta_id: ON DELETE SET NULL
  }

  /* ----------------------------------------------------------------- cartões */
  function salvarCartao(dados, id = null) {
    const nome = texto(dados, "nome");
    const total = dinheiro(dados, "limiteTotal", { minimo: 1 });
    const usadoInformado = dinheiro(dados, "limiteUsado", { obrigatorio: false, minimo: 0 });
    const fechamento = inteiro(dados, "fechamento", 10);
    const vencimento = inteiro(dados, "vencimento", 20);
    if (!(fechamento >= 1 && fechamento <= 31 && vencimento >= 1 && vencimento <= 31))
      throw new ErroDeNegocio("Os dias de fechamento e vencimento precisam estar entre 1 e 31.");
    const usado = usadoInformado || 0;
    if (usado > total) throw new ErroDeNegocio("O limite utilizado não pode ser maior que o limite total.");
    if (id === null)
      return inserir("INSERT INTO cartoes (usuario_id, nome, limite_total_centavos, limite_usado_centavos, fechamento, vencimento) VALUES (1, ?, ?, ?, ?, ?)",
                     [nome, total, usado, fechamento, vencimento]);
    buscar("cartoes", id);
    executar("UPDATE cartoes SET nome = ?, limite_total_centavos = ?, limite_usado_centavos = ?, fechamento = ?, vencimento = ? WHERE id = ?",
             [nome, total, usado, fechamento, vencimento, id]);
    return id;
  }
  function apagarCartao(id) {
    buscar("cartoes", id);
    if (valor("SELECT id FROM transacoes WHERE cartao_id = ? LIMIT 1", [id]) !== null)
      throw new ErroDeNegocio("Esse cartão tem transações. Apague ou mude as transações antes.", 409);
    executar("DELETE FROM cartoes WHERE id = ?", [id]); // pagamentos_fatura: ON DELETE CASCADE
  }
  /* Tira da conta e libera o limite do cartão. Pode ser parcial; a conta pode ficar negativa. */
  function pagarFatura(cartaoId, dados) {
    const v = dinheiro(dados, "valor", { minimo: 1 });
    const contaId = inteiro(dados, "contaId");
    const dia = data(dados, "data", false) || hoje();
    const cartao = buscar("cartoes", cartaoId, "Cartão não encontrado.");
    if (cartao.externo_id) throw new ErroDeNegocio("Esse cartão vem do banco: o pagamento aparece sozinho na próxima sincronização.");
    if (contaId === null) throw new ErroDeNegocio("Escolha a conta de onde sai o pagamento.");
    buscar("contas", contaId);
    if (cartao.limite_usado_centavos <= 0) throw new ErroDeNegocio("Esse cartão não tem fatura em aberto.");
    if (v > cartao.limite_usado_centavos)
      throw new ErroDeNegocio(`O pagamento não pode ser maior que o valor utilizado do cartão (${brl(cartao.limite_usado_centavos)}).`);
    executar("UPDATE contas SET saldo_centavos = saldo_centavos - ? WHERE id = ?", [v, contaId]);
    executar("UPDATE cartoes SET limite_usado_centavos = limite_usado_centavos - ? WHERE id = ?", [v, cartaoId]);
    return inserir("INSERT INTO pagamentos_fatura (usuario_id, cartao_id, conta_id, data, valor_centavos) VALUES (1, ?, ?, ?, ?)", [cartaoId, contaId, dia, v]);
  }
  function desfazerPagamento(cartaoId, id) {
    const cartao = buscar("cartoes", cartaoId, "Pagamento não encontrado.");
    const p = buscar("pagamentos_fatura", id, "Pagamento não encontrado.");
    if (p.cartao_id !== cartao.id) throw new ErroDeNegocio("Pagamento não encontrado.", 404);
    const usado = Math.max(0, cartao.limite_usado_centavos) + p.valor_centavos;
    if (usado > cartao.limite_total_centavos)
      throw new ErroDeNegocio("Desfazer esse pagamento faria o cartão passar do limite. Apague antes as compras feitas depois dele.", 409);
    executar("UPDATE cartoes SET limite_usado_centavos = ? WHERE id = ?", [usado, cartaoId]);
    if (p.conta_id !== null) executar("UPDATE contas SET saldo_centavos = saldo_centavos + ? WHERE id = ?", [p.valor_centavos, p.conta_id]);
    executar("DELETE FROM pagamentos_fatura WHERE id = ?", [id]);
  }

  /* -------------------------------------------------------------- categorias */
  function atualizarLimite(chave, dados) {
    const limite = dinheiro(dados, "limiteMensal", { minimo: 0 });
    const c = uma("SELECT tipo FROM categorias WHERE chave = ?", [chave]);
    if (!c || c.tipo !== "expense") throw new ErroDeNegocio("Categoria não encontrada.", 404);
    executar("UPDATE categorias SET limite_mensal_centavos = ? WHERE chave = ?", [limite, chave]);
  }

  /* -------------------------------------------------------------- transações */
  function validarTransacao(dados) {
    return { titulo: texto(dados, "titulo"), data: data(dados, "data"), categoria: texto(dados, "categoria"), tipo: dados.tipo,
             valor: dinheiro(dados, "valor", { minimo: 1 }), origemTipo: dados.origemTipo, origemId: inteiro(dados, "origemId") };
  }
  function lerTransacao(d) {
    if (d.tipo !== "income" && d.tipo !== "expense") throw new ErroDeNegocio("Tipo de transação inválido.");
    if ((d.origemTipo !== "conta" && d.origemTipo !== "cartao") || d.origemId === null) throw new ErroDeNegocio("Escolha a conta ou o cartão da transação.");
    if (d.tipo === "income" && d.origemTipo === "cartao") throw new ErroDeNegocio("Receitas entram numa conta, não no cartão de crédito.");
    if (!(d.origemId > 0 && d.origemId <= ID_MAXIMO)) throw new ErroDeNegocio("A conta ou o cartão escolhido não existe.");
    return { titulo: d.titulo, data: d.data, categoria: d.categoria, tipo: d.tipo, valor_centavos: d.valor,
             conta_id: d.origemTipo === "conta" ? d.origemId : null, cartao_id: d.origemTipo === "cartao" ? d.origemId : null };
  }
  /* fator = +1 ao lançar, -1 ao desfazer. Transação vinda do banco (externo_id) não mexe em nada. */
  function aplicarNoSaldo(tx, fator) {
    if (tx.externo_id) return;
    if (tx.conta_id !== null) {
      if (!uma("SELECT id FROM contas WHERE id = ?", [tx.conta_id])) throw new ErroDeNegocio("A conta ou o cartão escolhido não existe.");
      const delta = tx.tipo === "income" ? tx.valor_centavos : -tx.valor_centavos;
      executar("UPDATE contas SET saldo_centavos = saldo_centavos + ? WHERE id = ?", [delta * fator, tx.conta_id]);
      return;
    }
    mudarLimiteUsado(tx.cartao_id, tx.valor_centavos * fator, tx.valor_centavos);
  }
  /* O limite usado nunca fica abaixo de zero: apagar ou diminuir uma compra de fatura já paga não libera limite de novo. */
  function mudarLimiteUsado(cartaoId, delta, valorCompra) {
    const k = uma("SELECT limite_total_centavos AS total, limite_usado_centavos AS usado FROM cartoes WHERE id = ?", [cartaoId]);
    if (!k) throw new ErroDeNegocio("A conta ou o cartão escolhido não existe.");
    const usado = Math.max(0, Math.max(0, k.usado) + delta);
    executar("UPDATE cartoes SET limite_usado_centavos = ? WHERE id = ?", [usado, cartaoId]);
    if (delta > 0 && usado > k.total) {
      const disponivel = k.total - (usado - valorCompra);
      throw new ErroDeNegocio(`Limite insuficiente no cartão: disponível ${brl(Math.max(0, disponivel))}.`);
    }
  }
  function criarTransacao(d) {
    const tx = lerTransacao(d);
    categoria(tx.categoria, tx.tipo);
    aplicarNoSaldo(tx, +1);
    return inserir("INSERT INTO transacoes (usuario_id, titulo, data, categoria, tipo, valor_centavos, conta_id, cartao_id) VALUES (1, ?, ?, ?, ?, ?, ?, ?)",
                   [tx.titulo, tx.data, tx.categoria, tx.tipo, tx.valor_centavos, tx.conta_id, tx.cartao_id]);
  }
  function atualizarTransacao(id, d) {
    const antiga = buscar("transacoes", id, "Transação não encontrada.");
    const nova = lerTransacao(d);
    categoria(nova.categoria, nova.tipo);
    if (antiga.externo_id) {
      if (["data", "tipo", "conta_id", "cartao_id", "valor_centavos"].some((c) => nova[c] !== antiga[c]))
        throw new ErroDeNegocio("Transação que veio do banco só pode mudar título e categoria.");
      nova.externo_id = antiga.externo_id;
    }
    if (!antiga.externo_id && nova.cartao_id !== null && nova.cartao_id === antiga.cartao_id) {
      // mesmo cartão: só a diferença conta (a compra pode ser de uma fatura já paga)
      mudarLimiteUsado(nova.cartao_id, nova.valor_centavos - antiga.valor_centavos, nova.valor_centavos);
    } else {
      aplicarNoSaldo(antiga, -1);
      aplicarNoSaldo(nova, +1);
    }
    executar("UPDATE transacoes SET titulo = ?, data = ?, categoria = ?, tipo = ?, valor_centavos = ?, conta_id = ?, cartao_id = ? WHERE id = ?",
             [nova.titulo, nova.data, nova.categoria, nova.tipo, nova.valor_centavos, nova.conta_id, nova.cartao_id, id]);
    return id;
  }
  function apagarTransacao(id) {
    if (!(id > 0 && id <= ID_MAXIMO)) throw new ErroDeNegocio("Transação não encontrada.", 404);
    const antiga = uma("SELECT * FROM transacoes WHERE id = ?", [id]);
    if (!antiga) throw new ErroDeNegocio("Transação não encontrada.", 404);
    executar("DELETE FROM transacoes WHERE id = ?", [id]);
    aplicarNoSaldo(antiga, -1);
    if (antiga.externo_id) executar("INSERT OR IGNORE INTO transacoes_ignoradas (usuario_id, externo_id) VALUES (1, ?)", [antiga.externo_id]);
  }

  /* ------------------------------------------------------------------- metas
     O valor guardado é a soma dos aportes (item 12). */
  function validarMeta(dados) {
    return { titulo: texto(dados, "titulo"), valorAlvo: dinheiro(dados, "valorAlvo", { minimo: 1 }), valorAtual: dados.valorAtual,
             categoria: texto(dados, "categoria", false), dataLimite: data(dados, "dataLimite", false), prioridade: prioridade(dados) };
  }
  function salvarMeta(d, id = null) {
    const cat = categoria(d.categoria, "expense");
    if (id === null) {
      let inicial;
      try { inicial = dinheiro({ valorAtual: d.valorAtual }, "valorAtual", { obrigatorio: false, minimo: 0 }) || 0; }
      catch (e) { throw new ErroDeNegocio(e.mensagem); }
      if (inicial > d.valorAlvo) throw new ErroDeNegocio("O valor já guardado não pode ser maior que o valor alvo.");
      const nova = inserir("INSERT INTO metas (usuario_id, titulo, valor_alvo_centavos, categoria, data_limite, prioridade) VALUES (1, ?, ?, ?, ?, ?)",
                           [d.titulo, d.valorAlvo, cat, d.dataLimite, d.prioridade]);
      if (inicial > 0) // o valor já guardado vira o primeiro aporte, sem conta
        executar("INSERT INTO aportes_meta (usuario_id, meta_id, conta_id, data, valor_centavos) VALUES (1, ?, NULL, ?, ?)", [nova, hoje(), inicial]);
      return nova;
    }
    buscar("metas", id);
    const guardado = totalMetas()[id] || 0;
    if (d.valorAlvo < guardado) throw new ErroDeNegocio(`O valor alvo não pode ser menor que o já guardado (${brl(guardado)}).`);
    executar("UPDATE metas SET titulo = ?, valor_alvo_centavos = ?, categoria = ?, data_limite = ?, prioridade = ? WHERE id = ?",
             [d.titulo, d.valorAlvo, cat, d.dataLimite, d.prioridade, id]);
    return id;
  }
  /* Devolve às contas o que saiu delas. Com dinheiro guardado, pede confirmação (item 11). */
  function apagarMeta(id, confirmar) {
    buscar("metas", id);
    const guardado = totalMetas()[id] || 0;
    if (guardado > 0 && !confirmar)
      throw new ErroDeNegocio(`Essa meta tem ${brl(guardado)} guardados. Confirme para apagar: o que saiu das contas volta para elas.`, 409);
    let devolvido = 0;
    linhas("SELECT conta_id, SUM(valor_centavos) AS total FROM aportes_meta WHERE meta_id = ? AND conta_id IS NOT NULL GROUP BY conta_id", [id])
      .forEach(({ conta_id, total }) => {
        executar("UPDATE contas SET saldo_centavos = saldo_centavos + ? WHERE id = ?", [total, conta_id]);
        devolvido += total;
      });
    executar("DELETE FROM aportes_meta WHERE meta_id = ?", [id]);
    executar("DELETE FROM metas WHERE id = ?", [id]);
    return paraReais(devolvido);
  }
  /* Tira da conta e põe na meta, sem passar do alvo nem do saldo da conta (item 14). */
  function aportarMeta(metaId, dados) {
    const valorAporte = dinheiro(dados, "valor", { minimo: 1 });
    const contaId = inteiro(dados, "contaId");
    const meta = buscar("metas", metaId, "Meta não encontrada.");
    if (contaId === null) throw new ErroDeNegocio("Escolha a conta de onde sai o aporte.");
    const conta = buscar("contas", contaId, "Conta não encontrada.");
    const guardado = totalMetas()[metaId] || 0;
    const aplicado = Math.min(valorAporte, Math.max(0, meta.valor_alvo_centavos - guardado));
    if (aplicado <= 0) throw new ErroDeNegocio("Essa meta já foi atingida.");
    if (aplicado > conta.saldo_centavos) throw new ErroDeNegocio(`Saldo insuficiente na conta: disponível ${brl(Math.max(0, conta.saldo_centavos))}.`);
    executar("UPDATE contas SET saldo_centavos = saldo_centavos - ? WHERE id = ?", [aplicado, contaId]);
    executar("INSERT INTO aportes_meta (usuario_id, meta_id, conta_id, data, valor_centavos) VALUES (1, ?, ?, ?, ?)", [metaId, contaId, hoje(), aplicado]);
    return paraReais(aplicado);
  }

  /* ------------------------------------------------------ compras planejadas */
  function salvarPlanejada(dados, id = null) {
    const nome = texto(dados, "nome");
    const cat = texto(dados, "categoria", false);
    const estimado = dinheiro(dados, "valorEstimado", { obrigatorio: false, minimo: 0 });
    const desejada = data(dados, "dataDesejada", false);
    const prio = prioridade(dados);
    const comprado = verdadeiro(dados.comprado);
    const valores = [nome, categoria(cat, "expense"), estimado, desejada, prio, comprado];
    if (id === null)
      return inserir("INSERT INTO compras_planejadas (usuario_id, nome, categoria, valor_estimado_centavos, data_desejada, prioridade, comprado) VALUES (1, ?, ?, ?, ?, ?, ?)", valores);
    buscar("compras_planejadas", id);
    executar("UPDATE compras_planejadas SET nome = ?, categoria = ?, valor_estimado_centavos = ?, data_desejada = ?, prioridade = ?, comprado = ? WHERE id = ?",
             [...valores, id]);
    return id;
  }
  function alternarPlanejada(id) { buscar("compras_planejadas", id); executar("UPDATE compras_planejadas SET comprado = NOT comprado WHERE id = ?", [id]); }
  function apagarPlanejada(id) { buscar("compras_planejadas", id); executar("DELETE FROM compras_planejadas WHERE id = ?", [id]); }

  /* ------------------------------------------------------------ lista rápida */
  function criarRapida(dados) {
    const nome = texto(dados, "nome");
    const quantidade = inteiro(dados, "quantidade", 1);
    if (quantidade < 1) throw new ErroDeNegocio("A quantidade precisa ser pelo menos 1.");
    return inserir("INSERT INTO compras_rapidas (usuario_id, nome, quantidade, marcado) VALUES (1, ?, ?, 0)", [nome, quantidade]);
  }
  function atualizarRapida(id, dados) {
    const temValor = "valorReal" in dados, temMarcado = "marcado" in dados;
    const valorReal = temValor ? dinheiro(dados, "valorReal", { obrigatorio: false, minimo: 0 }) : null;
    const marcado = temMarcado ? verdadeiro(dados.marcado) : false;
    buscar("compras_rapidas", id);
    if (temValor) executar("UPDATE compras_rapidas SET valor_real_centavos = ? WHERE id = ?", [valorReal, id]);
    if (temMarcado) executar("UPDATE compras_rapidas SET marcado = ? WHERE id = ?", [marcado, id]);
  }
  function apagarRapida(id) { buscar("compras_rapidas", id); executar("DELETE FROM compras_rapidas WHERE id = ?", [id]); }
  function finalizarRapidas(dados) {
    const titulo = texto(dados, "titulo", false);
    const cat = texto(dados, "categoria", false);
    const origemId = inteiro(dados, "origemId");
    const total = valor("SELECT COALESCE(SUM(valor_real_centavos), 0) AS t FROM compras_rapidas WHERE marcado = 1");
    if (total <= 0) throw new ErroDeNegocio("Nenhum valor informado.");
    let tx;
    try {
      tx = validarTransacao({ titulo: titulo || "Compras do mercado", data: hoje(), categoria: cat, tipo: "expense",
                              valor: total / 100, origemTipo: dados.origemTipo, origemId });
    } catch (e) {
      if (e instanceof ErroDeValidacao) throw new ErroDeNegocio("Dados inválidos."); // como o ValidationError dentro da regra na API
      throw e;
    }
    criarTransacao(tx);
    executar("DELETE FROM compras_rapidas WHERE marcado = 1");
    return paraReais(total);
  }

  /* --------------------------------------------- sincronização (banco fictício)
     Mesmas regras de backend/sincronizacao.py e api/servicos.py: conta e cartão do banco
     entram uma vez e depois só têm saldo/limite atualizados; cada transação entra uma vez
     só; a que você apagar não volta; transferência entre contas suas fica de fora. */
  const POR_NOME = { "salary": "salario", "online courses": "educacao", "internet": "moradia", "video streaming": "lazer",
                     "credit card payment": "pular", "automatic investment": "pular" };
  const POR_PREFIXO = { "01": "outros_r", "04": "pular", "08": "compras", "09": "lazer", "10": "alimentacao", "11": "alimentacao",
                        "12": "lazer", "14": "lazer", "17": "moradia", "18": "saude", "19": "transporte", "21": "lazer" };
  function categoriaLocal(t, existentes) {
    const escolha = POR_NOME[(t.categoriaPluggy || "").trim().toLowerCase()] || POR_PREFIXO[String(t.categoriaPluggyId || "").slice(0, 2)];
    if (escolha === "pular") return "pular";
    if (escolha && existentes[escolha] === t.tipo) return escolha;
    return t.tipo === "income" ? "outros_r" : "outros";
  }
  /* O que o "Banco Exemplo" devolveria: um extrato dos últimos 15 dias, sempre igual para o mesmo dia
     (por isso sincronizar duas vezes no mesmo dia não traz nada de novo). Valores em reais, como a Pluggy. */
  function coletarBancoExemplo() {
    const modelos = [
      ["Padaria Pão Quente", "11010000", "expense", 18.9, "cartao"], ["Posto Avenida", "19010000", "expense", 150, "conta"],
      ["Mercado Bom Preço", "10000000", "expense", 212.35, "cartao"], ["App de corrida", "19050000", "expense", 27.4, "cartao"],
      ["Farmácia Saúde+", "18000000", "expense", 64.8, "conta"], ["Streaming de vídeo", "09000000", "expense", 39.9, "cartao"],
      ["Pix recebido · Ana", "01000000", "income", 120, "conta"], ["Transferência entre suas contas", "04000000", "expense", 500, "conta"],
      ["Restaurante Sabor Caseiro", "11000000", "expense", 86, "cartao"], ["Livraria Página", "08000000", "expense", 59.9, "cartao"],
    ];
    const round2 = (n) => Number(n.toFixed(2));
    const transacoes = [];
    const base = new Date();
    for (let i = 14; i >= 0; i--) {
      const d = new Date(base.getFullYear(), base.getMonth(), base.getDate() - i);
      const iso = isoDe(d);
      const semente = d.getDate() * 7 + d.getMonth() * 3;
      const quantas = semente % 3 === 0 ? 2 : 1;
      for (let k = 0; k < quantas; k++) {
        const [titulo, catId, tipo, v, origem] = modelos[(semente + k * 5) % modelos.length];
        transacoes.push({ externoId: "exemplo-" + iso + "-" + k, origem, externoOrigem: origem === "conta" ? "exemplo-conta" : "exemplo-cartao",
                          titulo, data: iso, tipo, valor: round2(v * (1 + ((semente + k) % 5) / 20)), categoriaPluggy: null, categoriaPluggyId: catId });
      }
    }
    const usado = round2(transacoes.filter((t) => t.origem === "cartao").reduce((s, t) => s + t.valor, 0) + 412.6);
    return {
      contas: [{ externoId: "exemplo-conta", nome: "Banco Exemplo · Conta corrente", saldo: 2315.4 }],
      cartoes: [{ externoId: "exemplo-cartao", nome: "Banco Exemplo · Cartão", limiteTotal: 3000, limiteUsado: Math.min(usado, 3000), fechamento: 3, vencimento: 10 }],
      transacoes, avisos: [],
    };
  }
  function gravarSincronizacao(coletado) {
    const contas = {}, cartoes = {};
    coletado.contas.forEach((c) => {
      const saldo = paraCentavos(c.saldo);
      const id = valor("SELECT id FROM contas WHERE externo_id = ?", [c.externoId]);
      if (id === null) contas[c.externoId] = inserir("INSERT INTO contas (usuario_id, nome, saldo_inicial_centavos, saldo_centavos, externo_id) VALUES (1, ?, ?, ?, ?)",
                                                     [c.nome, saldo, saldo, c.externoId]);
      else { executar("UPDATE contas SET saldo_centavos = ? WHERE id = ?", [saldo, id]); contas[c.externoId] = id; }
    });
    coletado.cartoes.forEach((c) => {
      const total = paraCentavos(c.limiteTotal), usado = paraCentavos(c.limiteUsado);
      const id = valor("SELECT id FROM cartoes WHERE externo_id = ?", [c.externoId]);
      if (id === null) cartoes[c.externoId] = inserir(
        "INSERT INTO cartoes (usuario_id, nome, limite_total_centavos, limite_usado_centavos, fechamento, vencimento, externo_id) VALUES (1, ?, ?, ?, ?, ?, ?)",
        [c.nome, total, usado, c.fechamento, c.vencimento, c.externoId]);
      else { executar("UPDATE cartoes SET limite_total_centavos = ?, limite_usado_centavos = ? WHERE id = ?", [total, usado, id]); cartoes[c.externoId] = id; }
    });
    const existentes = {};
    linhas("SELECT chave, tipo FROM categorias").forEach((c) => { existentes[c.chave] = c.tipo; });
    const ignoradas = new Set(linhas("SELECT externo_id FROM transacoes_ignoradas").map((l) => l.externo_id));
    const jaExistem = new Set(linhas("SELECT externo_id FROM transacoes WHERE externo_id IS NOT NULL").map((l) => l.externo_id));
    let novas = 0;
    coletado.transacoes.forEach((t) => {
      if (ignoradas.has(t.externoId) || jaExistem.has(t.externoId) || !t.data) return;
      const cat = categoriaLocal(t, existentes);
      if (cat === "pular") return;
      const contaId = t.origem === "conta" ? (contas[t.externoOrigem] ?? null) : null;
      const cartaoId = t.origem === "cartao" ? (cartoes[t.externoOrigem] ?? null) : null;
      if (contaId === null && cartaoId === null) return;
      executar("INSERT INTO transacoes (usuario_id, titulo, data, categoria, tipo, valor_centavos, conta_id, cartao_id, externo_id) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?)",
               [t.titulo, t.data, cat, t.tipo, paraCentavos(t.valor), contaId, cartaoId, t.externoId]);
      jaExistem.add(t.externoId);
      novas++;
    });
    const avisos = coletado.avisos || [];
    const quando = agora();
    executar("INSERT INTO sincronizacoes (usuario_id, data_hora, novas, avisos) VALUES (1, ?, ?, ?)", [quando, novas, avisos.join("\n") || null]);
    gravarConfig("pluggy_ultima_data", quando.slice(0, 10));
    return { novas, contas: Object.keys(contas).length, cartoes: Object.keys(cartoes).length, avisos };
  }

  /* -------------------------------------------------------------------- rotas
     As mesmas de api/main.py. `corpo: true` = a rota exige um objeto JSON no corpo. */
  const ID = "([^/]+)";
  const ROTAS = [
    ["GET", "/estado", {}, () => estado()],
    ["POST", "/contas", { corpo: true }, (c) => ({ id: salvarConta(c) })],
    ["PUT", `/contas/${ID}`, { corpo: true }, (c, id) => ({ id: salvarConta(c, id) })],
    ["DELETE", `/contas/${ID}`, {}, (c, id) => apagarConta(id)],
    ["POST", "/cartoes", { corpo: true }, (c) => ({ id: salvarCartao(c) })],
    ["PUT", `/cartoes/${ID}`, { corpo: true }, (c, id) => ({ id: salvarCartao(c, id) })],
    ["DELETE", `/cartoes/${ID}`, {}, (c, id) => apagarCartao(id)],
    ["POST", `/cartoes/${ID}/pagamentos`, { corpo: true }, (c, id) => ({ id: pagarFatura(id, c) })],
    ["DELETE", `/cartoes/${ID}/pagamentos/${ID}`, {}, (c, id, pagamento) => desfazerPagamento(id, pagamento)],
    ["PUT", "/categorias/([^/]+)", { corpo: true, chave: true }, (c, chave) => atualizarLimite(chave, c)],
    ["POST", "/transacoes", { corpo: true }, (c) => ({ id: criarTransacao(validarTransacao(c)) })],
    ["PUT", `/transacoes/${ID}`, { corpo: true }, (c, id) => { const d = validarTransacao(c); return { id: atualizarTransacao(id, d) }; }],
    ["DELETE", `/transacoes/${ID}`, {}, (c, id) => apagarTransacao(id)],
    ["POST", "/metas", { corpo: true }, (c) => ({ id: salvarMeta(validarMeta(c)) })],
    ["PUT", `/metas/${ID}`, { corpo: true }, (c, id) => { const d = validarMeta(c); return { id: salvarMeta(d, id) }; }],
    ["DELETE", `/metas/${ID}`, { corpo: "opcional" }, (c, id, q) =>
      ({ devolvido: apagarMeta(id, verdadeiro((c || {}).confirmar) || ["1", "true"].includes(q.get("confirmar"))) })],
    ["POST", `/metas/${ID}/aportes`, { corpo: true }, (c, id) => ({ aplicado: aportarMeta(id, c) })],
    ["POST", "/compras-planejadas", { corpo: true }, (c) => ({ id: salvarPlanejada(c) })],
    ["PUT", `/compras-planejadas/${ID}`, { corpo: true }, (c, id) => ({ id: salvarPlanejada(c, id) })],
    ["DELETE", `/compras-planejadas/${ID}`, {}, (c, id) => apagarPlanejada(id)],
    ["POST", `/compras-planejadas/${ID}/alternar`, {}, (c, id) => alternarPlanejada(id)],
    ["POST", "/compras-rapidas", { corpo: true }, (c) => ({ id: criarRapida(c) })],
    ["POST", "/compras-rapidas/finalizar", { corpo: true }, (c) => ({ total: finalizarRapidas(c) })],
    ["PUT", `/compras-rapidas/${ID}`, { corpo: true }, (c, id) => atualizarRapida(id, c)],
    ["DELETE", `/compras-rapidas/${ID}`, {}, (c, id) => apagarRapida(id)],
    ["POST", "/migracao/nada", {}, () => { if (lerConfig("migrado_localstorage") === null) gravarConfig("migrado_localstorage", "nada"); }],
    ["POST", "/sincronizar", { corpo: "opcional" }, () => gravarSincronizacao(coletarBancoExemplo())],
  ].map(([m, p, opcoes, f]) => ({ metodo: m, padrao: new RegExp("^" + p + "/?$"), opcoes, f }));

  const MENSAGEM_CORPO = "O corpo do pedido precisa ser um objeto JSON.";
  function erroDoBanco(e) {
    const m = String((e && e.message) || "");
    return /constraint failed/i.test(m) ? { status: 409, corpo: { erro: "O banco recusou a operação porque os dados não batem com os registros existentes." } } : null;
  }

  /* Atende um pedido como a API faria, numa transação: se der erro, nada fica gravado.
     Devolve { status, corpo }. Só funciona depois de iniciar(). */
  function atender(metodo, caminhoCompleto, corpo) {
    if (!db) throw new Error("Demo.iniciar() ainda não terminou.");
    const [caminho, busca = ""] = caminhoCompleto.split("?");
    const doCaminho = ROTAS.filter((r) => r.padrao.test(caminho));
    if (!doCaminho.length) return { status: 404, corpo: { erro: "Rota não encontrada." } };
    const rota = doCaminho.find((r) => r.metodo === metodo);
    if (!rota) return { status: 405, corpo: { erro: "Método não permitido." } };
    let dados = corpo === undefined ? undefined : JSON.parse(JSON.stringify(corpo)); // o mesmo que viajaria pela rede
    const grupos = rota.padrao.exec(caminho).slice(1).map((g) => decodeURIComponent(g));
    let args;
    if (rota.opcoes.chave) args = grupos;
    else {
      if (grupos.some((g) => !/^[+-]?\d+$/.test(g))) return { status: 400, corpo: { erro: "Dados inválidos." } }; // id não numérico
      args = grupos.map(Number);
    }
    if (rota.opcoes.corpo === true && !ehObjeto(dados)) return { status: 400, corpo: { erro: MENSAGEM_CORPO } };
    if (rota.opcoes.corpo === "opcional" && !vazio(dados) && !ehObjeto(dados)) return { status: 400, corpo: { erro: MENSAGEM_CORPO } };
    const escrita = metodo !== "GET";
    if (escrita) db.run("BEGIN");
    try {
      const resultado = rota.f(dados === undefined || dados === null ? (rota.opcoes.corpo === "opcional" ? null : {}) : dados,
                               ...args, new URLSearchParams(busca));
      if (escrita) { db.run("COMMIT"); salvar(); }
      return { status: 200, corpo: JSON.parse(JSON.stringify(resultado === undefined || resultado === null ? { ok: true } : resultado)) };
    } catch (e) {
      if (escrita) db.run("ROLLBACK");
      if (e instanceof ErroDeNegocio) return { status: e.status, corpo: { erro: e.mensagem } };
      const doBanco = erroDoBanco(e);
      if (doBanco) return doBanco;
      if (typeof console !== "undefined") console.error("Erro na demonstração:", e);
      return { status: 400, corpo: { erro: "Dados inválidos." } };
    }
  }

  /* --------------------------------------------------------- dados fictícios
     Vêm de js/data/demo-dados.js (DEMO_SEED), gerado por scripts/gerar_demo.py com o
     seed dos testes: 2 anos de movimento coerente, em centavos. As datas andam em meses
     inteiros para que o último mês dos dados seja sempre o mês em que a demo é aberta;
     o que cairia depois de hoje sai, e o efeito dele nos saldos é desfeito. */
  function deslocarMeses(iso, meses) {
    if (!iso) return iso;
    const [a, m, d] = iso.split("-").map(Number);
    const total = a * 12 + (m - 1) + meses;
    const ano = Math.floor(total / 12), mes = total % 12;
    const ultimo = new Date(ano, mes + 1, 0).getDate();
    return ano + "-" + doisDig(mes + 1) + "-" + doisDig(Math.min(d, ultimo));
  }
  function dadosDeExemplo(seed = typeof DEMO_SEED !== "undefined" ? DEMO_SEED : null, base = new Date()) {
    if (!seed) throw new Error("Dados da demonstração (js/data/demo-dados.js) não carregados.");
    const t = { seq: { ...(seed.seq || {}) } };
    TABELAS.forEach((n) => { t[n] = (seed.tabelas[n] || []).map((l) => ({ ...l })); });
    const [anoSeed, mesSeed] = seed.hoje.split("-").map(Number);
    const meses = (base.getFullYear() * 12 + base.getMonth()) - (anoSeed * 12 + mesSeed - 1);
    const hojeIso = isoDe(base);
    t.transacoes.forEach((x) => { x.data = deslocarMeses(x.data, meses); });
    t.aportes_meta.forEach((x) => { x.data = deslocarMeses(x.data, meses); });
    t.pagamentos_fatura.forEach((x) => { x.data = deslocarMeses(x.data, meses); });
    t.metas.forEach((x) => { x.data_limite = deslocarMeses(x.data_limite, meses); });
    t.compras_planejadas.forEach((x) => { x.data_desejada = deslocarMeses(x.data_desejada, meses); });
    const porId = (tabela, id) => t[tabela].find((l) => l.id === id);
    t.pagamentos_fatura = t.pagamentos_fatura.filter((x) => { // antes das compras: o limite que o pagamento liberou volta primeiro
      if (x.data <= hojeIso) return true;
      porId("cartoes", x.cartao_id).limite_usado_centavos += x.valor_centavos;
      if (x.conta_id !== null) porId("contas", x.conta_id).saldo_centavos += x.valor_centavos;
      return false;
    });
    t.transacoes = t.transacoes.filter((x) => {
      if (x.data <= hojeIso) return true;
      if (x.externo_id) return false; // vinda do banco: não mexeu em saldo
      if (x.conta_id !== null) porId("contas", x.conta_id).saldo_centavos -= x.tipo === "income" ? x.valor_centavos : -x.valor_centavos;
      else { const c = porId("cartoes", x.cartao_id); c.limite_usado_centavos = Math.max(0, c.limite_usado_centavos - x.valor_centavos); }
      return false;
    });
    t.aportes_meta = t.aportes_meta.filter((x) => {
      if (x.data <= hojeIso) return true;
      if (x.conta_id !== null) porId("contas", x.conta_id).saldo_centavos += x.valor_centavos;
      return false;
    });
    return t;
  }

  /* --------------------------------------------------- criar, guardar, restaurar */
  function abrirVazio() {
    if (db) db.close();
    db = new SQL.Database();
    db.run("PRAGMA foreign_keys = ON");
  }
  /* Cria o banco com o esquema da API v2 e as linhas dadas (formato das tabelas do SQLite). */
  function criarBanco(tabelas, esquema = DEMO_SEED.esquema) {
    abrirVazio();
    db.run("BEGIN");
    esquema.forEach((sql) => db.run(sql));
    TABELAS.forEach((nome) => {
      (tabelas[nome] || []).forEach((linha) => {
        const colunas = Object.keys(linha);
        executar(`INSERT INTO ${nome} (${colunas.join(", ")}) VALUES (${colunas.map(() => "?").join(", ")})`, colunas.map((c) => linha[c]));
      });
    });
    Object.entries(tabelas.seq || {}).forEach(([nome, seq]) => {
      if (valor("SELECT COUNT(*) FROM sqlite_sequence WHERE name = ?", [nome])) executar("UPDATE sqlite_sequence SET seq = MAX(seq, ?) WHERE name = ?", [seq, nome]);
      else executar("INSERT INTO sqlite_sequence (name, seq) VALUES (?, ?)", [nome, seq]);
    });
    db.run("COMMIT");
  }
  function paraBase64(bytes) {
    let s = "";
    for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    return btoa(s);
  }
  function deBase64(texto) {
    const s = atob(texto), bytes = new Uint8Array(s.length);
    for (let i = 0; i < s.length; i++) bytes[i] = s.charCodeAt(i);
    return bytes;
  }
  const temLocalStorage = () => { try { return typeof localStorage !== "undefined" && localStorage !== null; } catch (e) { return false; } };
  function salvar() {
    if (!temLocalStorage()) return;
    try {
      const bytes = db.export();
      db.run("PRAGMA foreign_keys = ON"); // export() reabre o banco e as PRAGMAs voltam ao padrão
      localStorage.setItem(DEMO_CHAVE, paraBase64(bytes));
    } catch (e) { /* aba anônima ou cota cheia: segue só na memória */ }
  }
  function carregarSalvo() {
    if (!temLocalStorage()) return false;
    try {
      DEMO_CHAVES_ANTIGAS.forEach((k) => localStorage.removeItem(k)); // formatos antigos da demo
      const salvo = localStorage.getItem(DEMO_CHAVE);
      if (!salvo) return false;
      if (db) db.close();
      db = new SQL.Database(deBase64(salvo));
      db.run("PRAGMA foreign_keys = ON");
      const ok = TABELAS.every((t) => valor("SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name = ?", [t]));
      if (!ok) { db.close(); db = null; }
      return ok;
    } catch (e) { db = null; return false; }
  }
  function restaurar() { criarBanco(dadosDeExemplo()); salvar(); }

  async function carregarBiblioteca() {
    if (SQL) return SQL;
    if (typeof initSqlJs !== "function") {
      if (typeof document === "undefined") throw new Error("sql.js não encontrado.");
      await new Promise((ok, falha) => {
        const s = document.createElement("script");
        s.src = SQLJS_URL + "sql-wasm.js";
        s.onload = ok;
        s.onerror = () => falha(new Error("falha ao baixar o sql.js"));
        document.head.appendChild(s);
      });
    }
    const opcoes = typeof document !== "undefined" ? { locateFile: (arquivo) => SQLJS_URL + arquivo } : {};
    SQL = await initSqlJs(opcoes);
    return SQL;
  }
  /* Carrega o sql.js e abre o banco salvo neste navegador (ou cria um com os dados de exemplo).
     { vazio: true } só carrega a biblioteca (os testes chamam usarTabelas depois). */
  function iniciar({ vazio = false } = {}) {
    if (!iniciando) {
      iniciando = (async () => {
        await carregarBiblioteca();
        if (!vazio && !carregarSalvo()) restaurar();
      })();
      iniciando.catch(() => { iniciando = null; }); // deixa tentar de novo (ex.: estava sem internet)
    }
    return iniciando;
  }
  /* Só para os testes: começa de tabelas dadas (as linhas do SQLite da API, com seq). */
  function usarTabelas(tabelas, esquema) { criarBanco(tabelas, esquema); }
  /* Só para os testes e para depurar: todas as linhas de todas as tabelas. */
  function tabelas() {
    const saida = {};
    TABELAS.forEach((n) => { saida[n] = linhas(`SELECT * FROM ${n} ORDER BY rowid`); });
    return saida;
  }

  return { iniciar, atender, restaurar, usarTabelas, tabelas, dadosDeExemplo, coletarBancoExemplo };
})();

/* Usado por apiRequest (js/data/api.js) no modo demonstração. Responde com um
   pequeno atraso, como um servidor de verdade, para as animações de "Salvando…". */
async function demoRequisicao(metodo, caminho, corpo) {
  try {
    await Demo.iniciar();
  } catch (e) {
    throw new Error("Não foi possível abrir o banco da demonstração (sql.js). Confira a internet e recarregue a página.");
  }
  return new Promise((resolve, reject) => {
    setTimeout(() => {
      const { status, corpo: resposta } = Demo.atender(metodo, caminho, corpo);
      if (status >= 400) reject(new Error(resposta.erro)); else resolve(resposta);
    }, metodo === "GET" ? 60 : caminho.startsWith("/sincronizar") ? 900 : 120);
  });
}
