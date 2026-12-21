/* ================= modo demonstração (sem servidor) =================
   Usado na versão publicada no GitHub Pages (ou em qualquer endereço com ?demo=1).
   Em vez de chamar o servidor Python, o painel conversa com este arquivo, que
   reproduz em JavaScript as mesmas regras do backend/repositorio.py e do
   backend/sincronizacao.py, sobre tabelas guardadas na memória do navegador.

   - Os dados são fictícios e ficam só neste navegador (localStorage). Nada é enviado
     para lugar nenhum: a demonstração não tem servidor.
   - A sincronização com os bancos usa um "Banco Exemplo" inventado.
   - As mensagens de erro são as mesmas do servidor. testes/paridade-demo.mjs roda
     milhares de operações aleatórias nos dois e confere se o resultado é igual. */

const MODO_DEMO = (() => {
  try {
    const q = new URLSearchParams(window.location.search);
    if (q.get("demo") === "0") return false;
    return q.has("demo") || window.location.hostname.endsWith(".github.io");
  } catch (e) { return false; }
})();

const DEMO_CHAVE = "meuDinheiroDemo_v1";

const Demo = (() => {
  const PRIORIDADES = ["Alta", "Média", "Baixa"];
  const VALOR_MAXIMO = 1000000000;
  const TAMANHO_TEXTO = 120;
  const TABELAS = ["configuracao", "contas", "cartoes", "categorias", "transacoes", "metas", "aportes_meta",
                   "compras_planejadas", "compras_rapidas", "sincronizacoes", "transacoes_ignoradas"];

  class ErroDeNegocio extends Error {
    constructor(mensagem, status = 400) { super(mensagem); this.mensagem = mensagem; this.status = status; }
  }

  let db = null; // { tabelas..., seq: { tabela: último id } }

  /* ------------------------------------------------------------ utilidades */
  const round2 = (n) => Number((Number(n) || 0).toFixed(2));
  const tamanho = (s) => Array.from(s).length;
  const brl = (v) => "R$ " + Number(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    .replace(/,/g, "X").replace(/\./g, ",").replace(/X/g, ".");
  const doisDig = (n) => String(n).padStart(2, "0");
  const isoDe = (d) => d.getFullYear() + "-" + doisDig(d.getMonth() + 1) + "-" + doisDig(d.getDate());
  const hoje = () => isoDe(new Date());
  const agora = () => { const d = new Date(); return isoDe(d) + " " + doisDig(d.getHours()) + ":" + doisDig(d.getMinutes()) + ":" + doisDig(d.getSeconds()); };
  const ehTextoOuNumero = (v) => typeof v === "string" || typeof v === "number";
  const vazio = (v) => v === null || v === undefined;

  function inserir(tabela, linha) {
    const id = linha.id !== undefined && linha.id !== null ? linha.id : (db.seq[tabela] || 0) + 1;
    db.seq[tabela] = Math.max(db.seq[tabela] || 0, id);
    const nova = { ...linha, id };
    db[tabela].push(nova);
    return id;
  }
  const achar = (tabela, id) => db[tabela].find((l) => l.id === id) || null;
  const config = (chave) => { const l = db.configuracao.find((c) => c.chave === chave); return l ? l.valor : null; };
  function gravarConfig(chave, valor) {
    const l = db.configuracao.find((c) => c.chave === chave);
    if (l) l.valor = String(valor); else db.configuracao.push({ chave, valor: String(valor) });
  }

  /* ------------------------------------------------------------- validação
     Mesmas regras e mensagens de backend/repositorio.py. */
  function texto(dados, campo, obrigatorio = true, maximo = TAMANHO_TEXTO) {
    let valor = dados[campo];
    if (!vazio(valor) && !ehTextoOuNumero(valor)) throw new ErroDeNegocio(`O campo '${campo}' precisa ser um texto.`);
    valor = vazio(valor) ? "" : String(valor).trim();
    if (obrigatorio && !valor) throw new ErroDeNegocio(`O campo '${campo}' é obrigatório.`);
    if (tamanho(valor) > maximo) throw new ErroDeNegocio(`O campo '${campo}' pode ter no máximo ${maximo} caracteres.`);
    return valor || null;
  }
  function numero(dados, campo, { obrigatorio = true, minimo = null, maximo = VALOR_MAXIMO } = {}) {
    const valor = dados[campo];
    if (vazio(valor) || (typeof valor === "string" && !valor.trim())) {
      if (obrigatorio) throw new ErroDeNegocio(`O campo '${campo}' é obrigatório.`);
      return null;
    }
    if (!ehTextoOuNumero(valor)) throw new ErroDeNegocio(`O campo '${campo}' precisa ser um número.`);
    const s = String(valor).trim().replaceAll(",", ".");
    let n = /^[+-]?(\d+\.?\d*|\.\d+)(e[+-]?\d+)?$/i.test(s) ? Number(s) : NaN;
    if (!Number.isFinite(n)) throw new ErroDeNegocio(`O campo '${campo}' precisa ser um número.`);
    n = round2(n);
    if (minimo !== null && n < minimo) throw new ErroDeNegocio(`O campo '${campo}' precisa ser no mínimo ${brl(minimo)}.`);
    if (Math.abs(n) > maximo) throw new ErroDeNegocio(`O campo '${campo}' passa do máximo permitido (${brl(maximo)}).`);
    return n;
  }
  function inteiro(dados, campo, padrao = null) {
    let valor = dados[campo];
    if (vazio(valor) || valor === "") return padrao;
    if (typeof valor === "string" && /^\s*-?\d{1,15}\s*$/.test(valor)) valor = Number(valor.trim());
    if (typeof valor !== "number" || !Number.isInteger(valor) || Math.abs(valor) >= 1e15)
      throw new ErroDeNegocio(`O campo '${campo}' precisa ser um número inteiro.`);
    return valor;
  }
  function data(dados, campo, obrigatorio = true) {
    const valor = texto(dados, campo, obrigatorio);
    if (valor === null) return null;
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(valor);
    const a = m && Number(m[1]), mes = m && Number(m[2]), d = m && Number(m[3]);
    const dt = m && new Date(Date.UTC(2000, mes - 1, d));
    const valida = m && a >= 1 && mes >= 1 && mes <= 12 && d >= 1 && dt.getUTCMonth() === mes - 1 &&
      (mes !== 2 || d <= 28 || (d === 29 && (a % 4 === 0 && (a % 100 !== 0 || a % 400 === 0))));
    if (!valida) throw new ErroDeNegocio(`Data inválida em '${campo}' (use AAAA-MM-DD).`);
    if (a < 1900 || a > 2100) throw new ErroDeNegocio(`A data em '${campo}' precisa estar entre 1900 e 2100.`);
    return valor;
  }
  function prioridade(dados) {
    const p = dados.prioridade || "Média";
    if (!PRIORIDADES.includes(p)) throw new ErroDeNegocio("Prioridade inválida.");
    return p;
  }
  function existe(tabela, id) { if (!achar(tabela, id)) throw new ErroDeNegocio("Registro não encontrado.", 404); }
  function categoria(chave, tipo = null) {
    if (chave === null) return null;
    const c = db.categorias.find((x) => x.chave === chave);
    if (!c) throw new ErroDeNegocio("Categoria não encontrada.");
    if (tipo !== null && c.tipo !== tipo)
      throw new ErroDeNegocio(tipo === "expense" ? "Essa categoria é de receita, não de despesa." : "Essa categoria é de despesa, não de receita.");
    return chave;
  }

  /* --------------------------------------------------------------- leitura */
  function porDataId(a, b) { return a.data < b.data ? -1 : a.data > b.data ? 1 : a.id - b.id; }
  function estado() {
    const aportes = {};
    [...db.aportes_meta].sort(porDataId).forEach((a) => { (aportes[a.meta_id] = aportes[a.meta_id] || []).push({ data: a.data, valor: a.valor }); });
    const ultima = db.sincronizacoes[db.sincronizacoes.length - 1];
    const porId = (a, b) => a.id - b.id;
    return {
      contas: [...db.contas].sort(porId).map((c) => ({ id: c.id, nome: c.nome, saldo: c.saldo, sincronizada: !!c.externo_id })),
      cartoes: [...db.cartoes].sort(porId).map((c) => ({ id: c.id, nome: c.nome, limiteTotal: c.limite_total, limiteUsado: c.limite_usado,
        fechamento: c.fechamento, vencimento: c.vencimento, sincronizada: !!c.externo_id })),
      categorias: db.categorias.filter((c) => c.tipo === "expense").map((c) => ({ key: c.chave, label: c.nome, color: c.cor, limiteMensal: c.limite_mensal })),
      transacoes: [...db.transacoes].sort(porDataId).map((t) => ({ id: t.id, titulo: t.titulo, data: t.data, categoria: t.categoria, tipo: t.tipo, valor: t.valor,
        origemTipo: t.conta_id !== null ? "conta" : "cartao", origemId: t.conta_id !== null ? t.conta_id : t.cartao_id, sincronizada: !!t.externo_id })),
      metas: [...db.metas].sort(porId).map((m) => ({ id: m.id, titulo: m.titulo, valorAlvo: m.valor_alvo, valorAtual: m.valor_atual, categoria: m.categoria,
        dataLimite: m.data_limite, prioridade: m.prioridade, aportes: aportes[m.id] || [] })),
      comprasPlanejadas: [...db.compras_planejadas].sort(porId).map((p) => ({ id: p.id, nome: p.nome, categoria: p.categoria, valorEstimado: p.valor_estimado,
        dataDesejada: p.data_desejada, prioridade: p.prioridade, comprado: !!p.comprado })),
      comprasRapidas: [...db.compras_rapidas].sort(porId).map((q) => ({ id: q.id, nome: q.nome, quantidade: q.quantidade, valorReal: q.valor_real, marcado: !!q.marcado })),
      precisaMigrarLocalStorage: config("migrado_localstorage") === null,
      sincronizacao: {
        configurada: true,
        ultima: ultima ? { quando: ultima.data_hora, novas: ultima.novas, avisos: ultima.avisos ? ultima.avisos.split("\n") : [] } : null,
      },
    };
  }

  /* ---------------------------------------------------------------- contas */
  function salvarConta(dados, id = null) {
    const nome = texto(dados, "nome"), saldo = numero(dados, "saldo");
    if (id === null) return inserir("contas", { nome, saldo, externo_id: null });
    existe("contas", id);
    Object.assign(achar("contas", id), { nome, saldo });
    return id;
  }
  function apagarConta(id) {
    existe("contas", id);
    if (db.transacoes.some((t) => t.conta_id === id)) throw new ErroDeNegocio("Essa conta tem transações. Apague ou mude as transações antes.", 409);
    db.aportes_meta.forEach((a) => { if (a.conta_id === id) a.conta_id = null; }); // ON DELETE SET NULL
    db.contas = db.contas.filter((c) => c.id !== id);
  }

  /* --------------------------------------------------------------- cartões */
  function salvarCartao(dados, id = null) {
    const fechamento = inteiro(dados, "fechamento", 10);
    const vencimento = inteiro(dados, "vencimento", 20);
    if (!(fechamento >= 1 && fechamento <= 31 && vencimento >= 1 && vencimento <= 31))
      throw new ErroDeNegocio("Os dias de fechamento e vencimento precisam estar entre 1 e 31.");
    const limite_total = numero(dados, "limiteTotal", { minimo: 0.01 });
    const limite_usado = numero(dados, "limiteUsado", { obrigatorio: false, minimo: 0 }) || 0;
    if (limite_usado > limite_total) throw new ErroDeNegocio("O limite utilizado não pode ser maior que o limite total.");
    const valores = { nome: texto(dados, "nome"), limite_total, limite_usado, fechamento, vencimento };
    if (id === null) return inserir("cartoes", { ...valores, externo_id: null });
    existe("cartoes", id);
    Object.assign(achar("cartoes", id), valores);
    return id;
  }
  function apagarCartao(id) {
    existe("cartoes", id);
    if (db.transacoes.some((t) => t.cartao_id === id)) throw new ErroDeNegocio("Esse cartão tem transações. Apague ou mude as transações antes.", 409);
    db.cartoes = db.cartoes.filter((c) => c.id !== id);
  }

  /* ------------------------------------------------------------ categorias */
  function atualizarLimite(chave, dados) {
    const limite = numero(dados, "limiteMensal", { minimo: 0 });
    const c = db.categorias.find((x) => x.chave === chave && x.tipo === "expense");
    if (!c) throw new ErroDeNegocio("Categoria não encontrada.", 404);
    c.limite_mensal = limite;
  }

  /* ------------------------------------------------------------ transações */
  function lerTransacao(dados) {
    const tipo = dados.tipo;
    if (tipo !== "income" && tipo !== "expense") throw new ErroDeNegocio("Tipo de transação inválido.");
    const origemTipo = dados.origemTipo;
    const origemId = inteiro(dados, "origemId");
    if ((origemTipo !== "conta" && origemTipo !== "cartao") || origemId === null) throw new ErroDeNegocio("Escolha a conta ou o cartão da transação.");
    if (tipo === "income" && origemTipo === "cartao") throw new ErroDeNegocio("Receitas entram numa conta, não no cartão de crédito.");
    const titulo = texto(dados, "titulo");
    const dataTx = data(dados, "data");
    const cat = texto(dados, "categoria");
    const valor = numero(dados, "valor", { minimo: 0.01 });
    return { titulo, data: dataTx, categoria: cat, tipo, valor,
             conta_id: origemTipo === "conta" ? origemId : null, cartao_id: origemTipo === "cartao" ? origemId : null };
  }
  function aplicarNoSaldo(tx, fator) {
    if (tx.externo_id) return;
    if (tx.conta_id !== null) {
      const c = achar("contas", tx.conta_id);
      if (!c) throw new ErroDeNegocio("A conta ou o cartão escolhido não existe.");
      const delta = tx.tipo === "income" ? tx.valor : -tx.valor;
      c.saldo = round2(c.saldo + delta * fator);
      return;
    }
    const k = achar("cartoes", tx.cartao_id);
    if (!k) throw new ErroDeNegocio("A conta ou o cartão escolhido não existe.");
    k.limite_usado = round2(k.limite_usado + tx.valor * fator);
    if (fator > 0 && k.limite_usado > k.limite_total + 0.001) {
      const disponivel = k.limite_total - (k.limite_usado - tx.valor);
      throw new ErroDeNegocio(`Limite insuficiente no cartão: disponível ${brl(Math.max(0, disponivel))}.`);
    }
  }
  function criarTransacao(dados) {
    const tx = lerTransacao(dados);
    categoria(tx.categoria, tx.tipo);
    aplicarNoSaldo(tx, +1);
    return inserir("transacoes", { ...tx, externo_id: null });
  }
  function atualizarTransacao(id, dados) {
    const antiga = achar("transacoes", id);
    if (!antiga) throw new ErroDeNegocio("Transação não encontrada.", 404);
    const nova = lerTransacao(dados);
    categoria(nova.categoria, nova.tipo);
    nova.externo_id = null;
    if (antiga.externo_id) {
      if (["data", "tipo", "conta_id", "cartao_id"].some((c) => nova[c] !== antiga[c]) || Math.abs(nova.valor - antiga.valor) > 0.001)
        throw new ErroDeNegocio("Transação que veio do banco só pode mudar título e categoria.");
      nova.externo_id = antiga.externo_id;
    }
    aplicarNoSaldo({ ...antiga }, -1);
    aplicarNoSaldo(nova, +1);
    Object.assign(antiga, { titulo: nova.titulo, data: nova.data, categoria: nova.categoria, tipo: nova.tipo,
                            valor: nova.valor, conta_id: nova.conta_id, cartao_id: nova.cartao_id });
    return id;
  }
  function apagarTransacao(id) {
    const antiga = achar("transacoes", id);
    if (!antiga) throw new ErroDeNegocio("Transação não encontrada.", 404);
    aplicarNoSaldo({ ...antiga }, -1);
    if (antiga.externo_id && !db.transacoes_ignoradas.some((i) => i.externo_id === antiga.externo_id))
      db.transacoes_ignoradas.push({ externo_id: antiga.externo_id });
    db.transacoes = db.transacoes.filter((t) => t.id !== id);
  }

  /* ----------------------------------------------------------------- metas */
  function salvarMeta(dados, id = null) {
    const titulo = texto(dados, "titulo");
    const valor_alvo = numero(dados, "valorAlvo", { minimo: 0.01 });
    const cat = categoria(texto(dados, "categoria", false), "expense");
    const data_limite = data(dados, "dataLimite", false);
    const prio = prioridade(dados);
    if (id === null) {
      const inicial = numero(dados, "valorAtual", { obrigatorio: false, minimo: 0 }) || 0;
      if (inicial > valor_alvo) throw new ErroDeNegocio("O valor já guardado não pode ser maior que o valor alvo.");
      const novo = inserir("metas", { titulo, valor_alvo, valor_atual: inicial, categoria: cat, data_limite, prioridade: prio });
      if (inicial > 0) inserir("aportes_meta", { meta_id: novo, conta_id: null, data: hoje(), valor: inicial });
      return novo;
    }
    const meta = achar("metas", id);
    if (!meta) throw new ErroDeNegocio("Registro não encontrado.", 404);
    if (valor_alvo < meta.valor_atual) throw new ErroDeNegocio(`O valor alvo não pode ser menor que o já guardado (${brl(meta.valor_atual)}).`);
    Object.assign(meta, { titulo, valor_alvo, categoria: cat, data_limite, prioridade: prio });
    return id;
  }
  function apagarMeta(id) {
    existe("metas", id);
    const porConta = {};
    db.aportes_meta.filter((a) => a.meta_id === id && a.conta_id !== null).forEach((a) => { porConta[a.conta_id] = (porConta[a.conta_id] || 0) + a.valor; });
    let devolvido = 0;
    Object.entries(porConta).forEach(([contaId, total]) => {
      const c = achar("contas", Number(contaId));
      if (c) c.saldo = round2(c.saldo + total);
      devolvido += total;
    });
    db.metas = db.metas.filter((m) => m.id !== id);
    db.aportes_meta = db.aportes_meta.filter((a) => a.meta_id !== id); // ON DELETE CASCADE
    return round2(devolvido);
  }
  function aportarMeta(metaId, dados) {
    const meta = achar("metas", metaId);
    if (!meta) throw new ErroDeNegocio("Meta não encontrada.", 404);
    const valor = numero(dados, "valor", { minimo: 0.01 });
    const contaId = inteiro(dados, "contaId");
    if (contaId === null) throw new ErroDeNegocio("Escolha a conta de onde sai o aporte.");
    const conta = achar("contas", contaId);
    if (!conta) throw new ErroDeNegocio("Conta não encontrada.", 404);
    const aplicado = round2(Math.min(valor, Math.max(0, meta.valor_alvo - meta.valor_atual)));
    if (aplicado <= 0) throw new ErroDeNegocio("Essa meta já foi atingida.");
    if (aplicado > conta.saldo + 0.001) throw new ErroDeNegocio(`Saldo insuficiente na conta: disponível ${brl(Math.max(0, conta.saldo))}.`);
    conta.saldo = round2(conta.saldo - aplicado);
    meta.valor_atual = round2(meta.valor_atual + aplicado);
    inserir("aportes_meta", { meta_id: metaId, conta_id: contaId, data: hoje(), valor: aplicado });
    return aplicado;
  }

  /* ---------------------------------------------------- compras planejadas */
  function salvarPlanejada(dados, id = null) {
    const valores = {
      nome: texto(dados, "nome"),
      categoria: categoria(texto(dados, "categoria", false), "expense"),
      valor_estimado: numero(dados, "valorEstimado", { obrigatorio: false, minimo: 0 }),
      data_desejada: data(dados, "dataDesejada", false),
      prioridade: prioridade(dados),
      comprado: dados.comprado ? 1 : 0,
    };
    if (id === null) return inserir("compras_planejadas", valores);
    existe("compras_planejadas", id);
    Object.assign(achar("compras_planejadas", id), valores);
    return id;
  }
  function alternarPlanejada(id) { existe("compras_planejadas", id); const p = achar("compras_planejadas", id); p.comprado = 1 - p.comprado; }
  function apagarPlanejada(id) { existe("compras_planejadas", id); db.compras_planejadas = db.compras_planejadas.filter((p) => p.id !== id); }

  /* ---------------------------------------------------------- lista rápida */
  function criarRapida(dados) {
    const quantidade = inteiro(dados, "quantidade", 1);
    if (quantidade < 1) throw new ErroDeNegocio("A quantidade precisa ser pelo menos 1.");
    return inserir("compras_rapidas", { nome: texto(dados, "nome"), quantidade, valor_real: null, marcado: 0 });
  }
  function atualizarRapida(id, dados) {
    existe("compras_rapidas", id);
    const q = achar("compras_rapidas", id);
    if ("valorReal" in dados) q.valor_real = numero(dados, "valorReal", { obrigatorio: false, minimo: 0 });
    if ("marcado" in dados) q.marcado = dados.marcado ? 1 : 0;
  }
  function apagarRapida(id) { existe("compras_rapidas", id); db.compras_rapidas = db.compras_rapidas.filter((q) => q.id !== id); }
  function finalizarRapidas(dados) {
    const total = round2(db.compras_rapidas.filter((q) => q.marcado === 1).reduce((s, q) => s + (q.valor_real || 0), 0));
    if (total <= 0) throw new ErroDeNegocio("Nenhum valor informado.");
    criarTransacao({ titulo: dados.titulo || "Compras do mercado", data: hoje(), categoria: dados.categoria, tipo: "expense",
                     valor: total, origemTipo: dados.origemTipo, origemId: dados.origemId });
    db.compras_rapidas = db.compras_rapidas.filter((q) => q.marcado !== 1);
    return total;
  }

  /* ------------------------------------------- sincronização (banco fictício)
     Mesmas regras de backend/sincronizacao.py: conta e cartão do banco entram uma
     vez e depois só têm saldo/limite atualizados; cada transação entra uma vez só;
     a que você apagar não volta; transferência entre contas suas fica de fora. */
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
     (por isso sincronizar duas vezes no mesmo dia não traz nada de novo). */
  function coletarBancoExemplo() {
    const modelos = [
      ["Padaria Pão Quente", "11010000", "expense", 18.9, "cartao"], ["Posto Avenida", "19010000", "expense", 150, "conta"],
      ["Mercado Bom Preço", "10000000", "expense", 212.35, "cartao"], ["App de corrida", "19050000", "expense", 27.4, "cartao"],
      ["Farmácia Saúde+", "18000000", "expense", 64.8, "conta"], ["Streaming de vídeo", "09000000", "expense", 39.9, "cartao"],
      ["Pix recebido · Ana", "01000000", "income", 120, "conta"], ["Transferência entre suas contas", "04000000", "expense", 500, "conta"],
      ["Restaurante Sabor Caseiro", "11000000", "expense", 86, "cartao"], ["Livraria Página", "08000000", "expense", 59.9, "cartao"],
    ];
    const transacoes = [];
    const base = new Date();
    for (let i = 14; i >= 0; i--) {
      const d = new Date(base.getFullYear(), base.getMonth(), base.getDate() - i);
      const iso = isoDe(d);
      const semente = d.getDate() * 7 + d.getMonth() * 3;
      const quantas = semente % 3 === 0 ? 2 : 1;
      for (let k = 0; k < quantas; k++) {
        const [titulo, catId, tipo, valor, origem] = modelos[(semente + k * 5) % modelos.length];
        transacoes.push({ externoId: "exemplo-" + iso + "-" + k, origem, externoOrigem: origem === "conta" ? "exemplo-conta" : "exemplo-cartao",
                          titulo, data: iso, tipo, valor: round2(valor * (1 + ((semente + k) % 5) / 20)), categoriaPluggy: null, categoriaPluggyId: catId });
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
      const linha = db.contas.find((x) => x.externo_id === c.externoId);
      if (linha) { linha.saldo = c.saldo; contas[c.externoId] = linha.id; }
      else contas[c.externoId] = inserir("contas", { nome: c.nome, saldo: c.saldo, externo_id: c.externoId });
    });
    coletado.cartoes.forEach((c) => {
      const linha = db.cartoes.find((x) => x.externo_id === c.externoId);
      if (linha) { Object.assign(linha, { limite_total: c.limiteTotal, limite_usado: c.limiteUsado }); cartoes[c.externoId] = linha.id; }
      else cartoes[c.externoId] = inserir("cartoes", { nome: c.nome, limite_total: c.limiteTotal, limite_usado: c.limiteUsado,
                                                       fechamento: c.fechamento, vencimento: c.vencimento, externo_id: c.externoId });
    });
    const existentes = {};
    db.categorias.forEach((c) => { existentes[c.chave] = c.tipo; });
    const ignoradas = new Set(db.transacoes_ignoradas.map((i) => i.externo_id));
    let novas = 0;
    coletado.transacoes.forEach((t) => {
      if (ignoradas.has(t.externoId) || !t.data) return;
      const cat = categoriaLocal(t, existentes);
      if (cat === "pular") return;
      const conta_id = t.origem === "conta" ? (contas[t.externoOrigem] ?? null) : null;
      const cartao_id = t.origem === "cartao" ? (cartoes[t.externoOrigem] ?? null) : null;
      if (conta_id === null && cartao_id === null) return;
      if (db.transacoes.some((x) => x.externo_id === t.externoId)) return; // INSERT OR IGNORE
      inserir("transacoes", { titulo: t.titulo, data: t.data, categoria: cat, tipo: t.tipo, valor: t.valor, conta_id, cartao_id, externo_id: t.externoId });
      novas++;
    });
    const avisos = coletado.avisos || [];
    inserir("sincronizacoes", { data_hora: agora(), novas, avisos: avisos.join("\n") || null });
    gravarConfig("pluggy_ultima_data", hoje());
    return { novas, contas: Object.keys(contas).length, cartoes: Object.keys(cartoes).length, avisos };
  }

  /* ------------------------------------------------------------------ rotas
     As mesmas de backend/rotas.py. */
  const N = "(\\d{1,15})";
  const ROTAS = [
    ["GET", "/estado", () => estado()],
    ["POST", "/contas", (c) => ({ id: salvarConta(c) })],
    ["PUT", `/contas/${N}`, (c, i) => ({ id: salvarConta(c, Number(i)) })],
    ["DELETE", `/contas/${N}`, (c, i) => apagarConta(Number(i))],
    ["POST", "/cartoes", (c) => ({ id: salvarCartao(c) })],
    ["PUT", `/cartoes/${N}`, (c, i) => ({ id: salvarCartao(c, Number(i)) })],
    ["DELETE", `/cartoes/${N}`, (c, i) => apagarCartao(Number(i))],
    ["PUT", "/categorias/([a-z0-9_]+)", (c, chave) => atualizarLimite(chave, c)],
    ["POST", "/transacoes", (c) => ({ id: criarTransacao(c) })],
    ["PUT", `/transacoes/${N}`, (c, i) => ({ id: atualizarTransacao(Number(i), c) })],
    ["DELETE", `/transacoes/${N}`, (c, i) => apagarTransacao(Number(i))],
    ["POST", "/metas", (c) => ({ id: salvarMeta(c) })],
    ["PUT", `/metas/${N}`, (c, i) => ({ id: salvarMeta(c, Number(i)) })],
    ["DELETE", `/metas/${N}`, (c, i) => ({ devolvido: apagarMeta(Number(i)) })],
    ["POST", `/metas/${N}/aportes`, (c, i) => ({ aplicado: aportarMeta(Number(i), c) })],
    ["POST", "/compras-planejadas", (c) => ({ id: salvarPlanejada(c) })],
    ["PUT", `/compras-planejadas/${N}`, (c, i) => ({ id: salvarPlanejada(c, Number(i)) })],
    ["DELETE", `/compras-planejadas/${N}`, (c, i) => apagarPlanejada(Number(i))],
    ["POST", `/compras-planejadas/${N}/alternar`, (c, i) => alternarPlanejada(Number(i))],
    ["POST", "/compras-rapidas", (c) => ({ id: criarRapida(c) })],
    ["PUT", `/compras-rapidas/${N}`, (c, i) => atualizarRapida(Number(i), c)],
    ["DELETE", `/compras-rapidas/${N}`, (c, i) => apagarRapida(Number(i))],
    ["POST", "/compras-rapidas/finalizar", (c) => ({ total: finalizarRapidas(c) })],
    ["POST", "/migracao/nada", () => { if (config("migrado_localstorage") === null) gravarConfig("migrado_localstorage", "nada"); }],
    ["POST", "/sincronizar", () => gravarSincronizacao(coletarBancoExemplo())],
  ].map(([m, p, f]) => [m, new RegExp("^" + p + "/?$"), f]);

  /* Atende um pedido como o servidor faria: tudo ou nada (se der erro, as tabelas voltam como estavam).
     Devolve { status, corpo }. */
  function atender(metodo, caminho, corpo) {
    if (!db) carregar();
    const rota = ROTAS.find(([m, p]) => m === metodo && p.test(caminho));
    if (!rota) return { status: 404, corpo: { erro: "Rota não encontrada." } };
    let dados = {};
    if (corpo !== undefined) {
      dados = JSON.parse(JSON.stringify(corpo)); // o mesmo que viajaria pela rede
      if (dados === null || typeof dados !== "object" || Array.isArray(dados))
        return { status: 400, corpo: { erro: "O corpo do pedido precisa ser um objeto JSON." } };
    }
    const copia = JSON.stringify(db);
    try {
      const grupos = rota[1].exec(caminho).slice(1);
      const resultado = rota[2](dados, ...grupos);
      if (metodo !== "GET") salvar();
      return { status: 200, corpo: JSON.parse(JSON.stringify(resultado === undefined || resultado === null ? { ok: true } : resultado)) };
    } catch (e) {
      db = JSON.parse(copia); // ROLLBACK
      if (e instanceof ErroDeNegocio) return { status: e.status, corpo: { erro: e.mensagem } };
      if (typeof console !== "undefined") console.error("Erro na demonstração:", e);
      return { status: 400, corpo: { erro: "Dados inválidos." } };
    }
  }

  /* --------------------------------------------------- guardar e restaurar */
  function salvar() {
    try { if (typeof localStorage !== "undefined") localStorage.setItem(DEMO_CHAVE, JSON.stringify(db)); } catch (e) { /* aba anônima cheia: segue só na memória */ }
  }
  function carregar() {
    let salvo = null;
    try { salvo = typeof localStorage !== "undefined" ? JSON.parse(localStorage.getItem(DEMO_CHAVE) || "null") : null; } catch (e) { salvo = null; }
    if (salvo && TABELAS.every((t) => Array.isArray(salvo[t])) && salvo.seq) db = salvo;
    else { db = dadosDeExemplo(); salvar(); }
  }
  function restaurar() { db = dadosDeExemplo(); salvar(); }
  /* Só para os testes: começa de tabelas dadas (as mesmas do SQLite). */
  function usarTabelas(tabelas) {
    db = { seq: {} };
    TABELAS.forEach((t) => { db[t] = (tabelas[t] || []).map((l) => ({ ...l })); });
    TABELAS.forEach((t) => { db.seq[t] = Math.max(0, ...(tabelas.seq && tabelas.seq[t] !== undefined ? [tabelas.seq[t]] : []), ...db[t].map((l) => l.id || 0)); });
  }

  /* --------------------------------------------------------- dados fictícios
     Seis meses de movimento até hoje, sempre com datas relativas ao dia em que a
     demonstração é aberta, para os gráficos nunca ficarem vazios. Os valores
     variam um pouco de mês a mês, mas são sempre os mesmos para o mesmo mês. */
  function dadosDeExemplo() {
    const t = { seq: {} };
    TABELAS.forEach((n) => { t[n] = []; });
    t.configuracao.push({ chave: "migrado_localstorage", valor: "demo" }, { chave: "versao_esquema", valor: "2" });
    [["salario", "Salário", "#7FBFA0", "income", 0], ["freelance", "Freelance", "#A7D9BE", "income", 0], ["outros_r", "Outros", "#CFCABA", "income", 0],
     ["moradia", "Moradia", "#D4AF6A", "expense", 2200], ["alimentacao", "Alimentação", "#E0847F", "expense", 1100],
     ["compras", "Compras", "#B79AE0", "expense", 450], ["transporte", "Transporte", "#7FBFA0", "expense", 400],
     ["educacao", "Educação", "#6FC2C6", "expense", 300], ["lazer", "Lazer", "#8CA9D8", "expense", 350],
     ["saude", "Saúde", "#D98CB3", "expense", 250], ["outros", "Outros", "#9AA5A3", "expense", 200]]
      .forEach(([chave, nome, cor, tipo, limite]) => t.categorias.push({ chave, nome, cor, tipo, limite_mensal: limite }));
    t.contas.push({ id: 1, nome: "Conta Digital", saldo: 7342.18, externo_id: null },
                  { id: 2, nome: "Banco Tradicional", saldo: 2860.5, externo_id: null },
                  { id: 3, nome: "Carteira (dinheiro)", saldo: 180, externo_id: null });
    const base = new Date();
    const dia = (mesesAtras, d) => {
      const ultimo = new Date(base.getFullYear(), base.getMonth() - mesesAtras + 1, 0).getDate();
      return isoDe(new Date(base.getFullYear(), base.getMonth() - mesesAtras, Math.min(d, ultimo)));
    };
    const hojeIso = isoDe(base);
    let id = 0;
    const tx = (titulo, data, categoria, tipo, valor, origem) => {
      if (data > hojeIso) return;
      const [o, oid] = origem.split(":");
      t.transacoes.push({ id: ++id, titulo, data, categoria, tipo, valor: round2(valor), conta_id: o === "conta" ? Number(oid) : null,
                          cartao_id: o === "cartao" ? Number(oid) : null, externo_id: null });
    };
    const varia = (valor, m, k) => valor * (1 + (((m * 7 + k * 13) % 11) - 5) / 50);
    let usadoCartao1 = 0, usadoCartao2 = 0;
    for (let m = 5; m >= 0; m--) {
      tx("Salário", dia(m, 5), "salario", "income", 6800, "conta:1");
      if (m % 2 === 0) tx("Projeto freelance", dia(m, 18), "freelance", "income", varia(1500, m, 1), "conta:1");
      tx("Aluguel", dia(m, 6), "moradia", "expense", 1800, "conta:1");
      tx("Conta de luz", dia(m, 10), "moradia", "expense", varia(210, m, 2), "conta:2");
      tx("Internet", dia(m, 12), "moradia", "expense", 99.9, "conta:2");
      tx("Supermercado", dia(m, 3), "alimentacao", "expense", varia(520, m, 3), "cartao:1");
      tx("Feira e hortifrúti", dia(m, 16), "alimentacao", "expense", varia(140, m, 4), "conta:3");
      tx("Restaurante", dia(m, 14), "alimentacao", "expense", varia(165, m, 5), "cartao:1");
      tx("Aplicativo de transporte", dia(m, 8), "transporte", "expense", varia(95, m, 6), "cartao:1");
      tx("Combustível", dia(m, 20), "transporte", "expense", varia(230, m, 7), "conta:2");
      tx("Curso online", dia(m, 11), "educacao", "expense", 189.9, "cartao:2");
      tx("Cinema e streaming", dia(m, 22), "lazer", "expense", varia(110, m, 8), "cartao:2");
      tx("Farmácia", dia(m, 9), "saude", "expense", varia(85, m, 9), "conta:2");
      if (m % 3 === 1) tx("Loja de roupas", dia(m, 25), "compras", "expense", varia(320, m, 10), "cartao:1");
      if (m === 2) tx("Presente de aniversário", dia(m, 27), "outros", "expense", 150, "cartao:2");
    }
    t.transacoes.forEach((x) => {
      const mesesAtras = (base.getFullYear() - Number(x.data.slice(0, 4))) * 12 + base.getMonth() + 1 - Number(x.data.slice(5, 7));
      if (mesesAtras > 1) return; // faturas anteriores já foram pagas
      if (x.cartao_id === 1) usadoCartao1 += x.valor;
      if (x.cartao_id === 2) usadoCartao2 += x.valor;
    });
    t.cartoes.push({ id: 1, nome: "Cartão Platinum", limite_total: 6000, limite_usado: round2(usadoCartao1), fechamento: 28, vencimento: 5, externo_id: null },
                   { id: 2, nome: "Cartão Básico", limite_total: 2500, limite_usado: round2(usadoCartao2), fechamento: 10, vencimento: 17, externo_id: null });
    const futuro = (dias) => isoDe(new Date(base.getFullYear(), base.getMonth(), base.getDate() + dias));
    const passado = (meses) => dia(meses, 1);
    t.metas.push({ id: 1, titulo: "Viagem de férias", valor_alvo: 5000, valor_atual: 2600, categoria: "lazer", data_limite: futuro(150), prioridade: "Alta" },
                 { id: 2, titulo: "Reserva de emergência", valor_alvo: 18000, valor_atual: 9400, categoria: "outros", data_limite: futuro(330), prioridade: "Alta" },
                 { id: 3, titulo: "Notebook novo", valor_alvo: 6500, valor_atual: 3900, categoria: "compras", data_limite: futuro(75), prioridade: "Média" },
                 { id: 4, titulo: "Curso de idiomas", valor_alvo: 2400, valor_atual: 600, categoria: "educacao", data_limite: futuro(210), prioridade: "Baixa" });
    [[1, 4, 1000], [1, 2, 800], [1, 0, 800], [2, 5, 3000], [2, 4, 1600], [2, 3, 1600], [2, 1, 1600], [2, 0, 1600],
     [3, 3, 1500], [3, 1, 1200], [3, 0, 1200], [4, 1, 600]]
      .forEach(([meta, meses, valor], i) => t.aportes_meta.push({ id: i + 1, meta_id: meta, conta_id: null, data: passado(meses), valor }));
    [["Fone de ouvido sem fio", "compras", 350, 20, "Média", 0], ["Cadeira de escritório", "compras", 890, 45, "Alta", 0],
     ["Presente de fim de ano", "outros", 200, 10, "Alta", 0], ["Livro de finanças pessoais", "educacao", 59.9, 15, "Baixa", 1],
     ["Air fryer", "compras", 420, 60, "Média", 0], ["Tênis de corrida", "saude", 480, 90, "Baixa", 0]]
      .forEach(([nome, categoria, valor, dias, prio, comprado], i) => t.compras_planejadas.push({ id: i + 1, nome, categoria, valor_estimado: valor,
        data_desejada: futuro(dias), prioridade: prio, comprado }));
    [["Arroz 5 kg", 1, 27.9, 1], ["Feijão", 2, 17, 1], ["Leite", 6, null, 0], ["Café", 1, null, 0], ["Frutas variadas", 1, 32, 1]]
      .forEach(([nome, quantidade, valor, marcado], i) => t.compras_rapidas.push({ id: i + 1, nome, quantidade, valor_real: valor, marcado }));
    TABELAS.forEach((n) => { t.seq[n] = Math.max(0, ...t[n].map((l) => l.id || 0)); });
    return t;
  }

  return { atender, restaurar, usarTabelas, tabelas: () => db, dadosDeExemplo, coletarBancoExemplo };
})();

/* Usado por apiRequest (js/data/api.js) no modo demonstração. Responde com um
   pequeno atraso, como um servidor de verdade, para as animações de "Salvando…". */
function demoRequisicao(metodo, caminho, corpo) {
  return new Promise((resolve, reject) => {
    setTimeout(() => {
      const { status, corpo: resposta } = Demo.atender(metodo, caminho, corpo);
      if (status >= 400) reject(new Error(resposta.erro)); else resolve(resposta);
    }, metodo === "GET" ? 60 : caminho.startsWith("/sincronizar") ? 900 : 120);
  });
}
