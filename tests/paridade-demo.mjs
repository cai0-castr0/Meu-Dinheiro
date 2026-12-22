// Teste de paridade: o modo demonstração (js/data/demo.js, SQLite no navegador)
// precisa se comportar exatamente como a API v2 (api/). Este script faz milhares de
// pedidos aleatórios (válidos e inválidos) nos dois, a partir do mesmo banco, e
// confere depois de cada um se a resposta e o estado completo são iguais. Também
// confere que o esquema SQL da demo é o mesmo que o Alembic cria para a API.
//
// Uso (precisa de Node 18+, do pacote sql.js e do Python com requirements-dev.txt):
//   npm install sql.js@1.17.0     (ou NODE_PATH apontando para um node_modules que tenha)
//   node tests/paridade-demo.mjs [pedidos] [semente] [--seed]   (--seed: começa dos dados da demo)
import { spawn } from "node:child_process";
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { createInterface } from "node:readline";
import vm from "node:vm";
import path from "node:path";
import { fileURLToPath } from "node:url";

const AQUI = path.dirname(fileURLToPath(import.meta.url));
const TOTAL = Number(process.argv[2] || 3000);
let semente = Number(process.argv[3] || 20261221);
const PYTHON = process.env.PYTHON || (process.platform === "win32" ? "py" : "python3");

// ---------- demo.js carregado fora do navegador
const require = createRequire(import.meta.url);
const ctx = vm.createContext({ console, setTimeout, URLSearchParams, initSqlJs: require("sql.js") });
vm.runInContext(readFileSync(path.join(AQUI, "../js/data/demo-dados.js"), "utf8") + "\n" +
                readFileSync(path.join(AQUI, "../js/data/demo.js"), "utf8") + "\n;globalThis.__Demo = Demo; globalThis.__Seed = DEMO_SEED;", ctx);
const Demo = ctx.__Demo;
await Demo.iniciar({ vazio: true });

// ---------- backend Python
const py = spawn(PYTHON, [path.join(AQUI, "apoio_paridade.py"), ...(process.argv.includes("--seed") ? ["--seed"] : [])], { cwd: AQUI, stdio: ["pipe", "pipe", "inherit"] });
const linhas = createInterface({ input: py.stdout });
const fila = [];
linhas.on("line", (l) => fila.shift()(JSON.parse(l)));
const proxima = () => new Promise((r) => fila.push(r));
const pedirPy = (obj) => { const p = proxima(); py.stdin.write(JSON.stringify(obj) + "\n"); return p; };

// ---------- aleatório reproduzível
function rnd() { // mulberry32
  semente = (semente + 0x6D2B79F5) | 0;
  let t = Math.imul(semente ^ (semente >>> 15), 1 | semente);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
}
const escolher = (lista) => lista[Math.floor(rnd() * lista.length)];
const chance = (p) => rnd() < p;

function valorAleatorio() {
  if (chance(0.75)) { const v = Math.round(rnd() * 50000) / 100; return chance(0.3) ? String(v).replace(".", ",") : v; }
  return escolher([0, -5, "abc", "", null, true, "1e3", 0.004, 1e10, "12,345", " 7 ", [], {}, "1.234,56", 999999999.99, 0.01]);
}
function dataAleatoria() {
  if (chance(0.85)) {
    const d = new Date(2026, Math.floor(rnd() * 12), 1 + Math.floor(rnd() * 28));
    return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
  }
  return escolher(["2026-02-30", "2024-02-29", "2023-02-29", "1899-12-31", "2101-01-01", "21/12/2026", "", null, 20261221, "2026-13-01", "0000-01-01", "2026-1-5"]);
}
function textoAleatorio() {
  if (chance(0.85)) return escolher(["Mercado", "Padaria do Zé", "Conta 💰", "  espaços  ", "Ação & reação", "Salário"]) + " " + Math.floor(rnd() * 100);
  return escolher(["", "   ", null, 123, true, "x".repeat(121), "x".repeat(120), "🙂".repeat(120), ["a"]]);
}
const PRIOS = ["Alta", "Média", "Baixa", "", null, "Urgente"];

function gerar(estado) {
  const ids = (lista) => lista.map((x) => x.id);
  const algum = (lista) => (lista.length && chance(0.9) ? escolher(ids(lista)) : escolher([0, 9999, 123456789012345]));
  const contaIds = ids(estado.contas), cartaoIds = ids(estado.cartoes);
  const catsDesp = estado.categorias.map((c) => c.key);
  const origem = () => (chance(0.6) ? { origemTipo: "conta", origemId: algum(estado.contas) }
    : chance(0.9) ? { origemTipo: "cartao", origemId: algum(estado.cartoes) } : { origemTipo: escolher(["pix", null]), origemId: escolher([1, "1", "x", null]) });
  const transacao = () => {
    const tipo = chance(0.7) ? "expense" : chance(0.9) ? "income" : escolher(["despesa", null]);
    const cat = tipo === "income" ? escolher(["salario", "freelance", "outros_r", "moradia"]) : chance(0.9) ? escolher(catsDesp) : escolher(["salario", "inexistente", ""]);
    return { titulo: textoAleatorio(), valor: valorAleatorio(), data: dataAleatoria(), categoria: cat, tipo, ...origem() };
  };
  const meta = () => ({ titulo: textoAleatorio(), valorAlvo: valorAleatorio(), valorAtual: chance(0.5) ? valorAleatorio() : undefined,
    categoria: chance(0.8) ? escolher([...catsDesp, "", null]) : "salario", dataLimite: chance(0.7) ? dataAleatoria() : "", prioridade: escolher(PRIOS) });
  const planejada = () => ({ nome: textoAleatorio(), categoria: escolher([...catsDesp, "", null, "freelance"]), valorEstimado: chance(0.7) ? valorAleatorio() : "",
    dataDesejada: chance(0.7) ? dataAleatoria() : null, prioridade: escolher(PRIOS), comprado: chance(0.3) });
  const ops = [
    [6, () => ["POST", "/transacoes", transacao()]],
    [3, () => ["PUT", "/transacoes/" + algum(estado.transacoes), transacao()]],
    [3, () => { const t = estado.transacoes.length ? escolher(estado.transacoes) : null;
               return t ? ["PUT", "/transacoes/" + t.id, { ...t, titulo: textoAleatorio(), categoria: chance(0.7) ? t.categoria : escolher(catsDesp), valor: chance(0.8) ? t.valor : valorAleatorio() }] : ["GET", "/estado"]; }],
    [3, () => ["DELETE", "/transacoes/" + algum(estado.transacoes)]],
    [2, () => ["POST", "/contas", { nome: textoAleatorio(), saldo: valorAleatorio() }]],
    [1, () => ["PUT", "/contas/" + algum(estado.contas), { nome: textoAleatorio(), saldo: valorAleatorio() }]],
    [1, () => ["PUT", "/contas/" + algum(estado.contas), { nome: textoAleatorio(), saldoInicial: valorAleatorio() }]],
    [1, () => ["POST", "/contas", escolher([{ nome: textoAleatorio() }, { nome: textoAleatorio(), saldoInicial: valorAleatorio() }, [], null])]],
    [1, () => ["DELETE", "/contas/" + algum(estado.contas)]],
    [2, () => ["POST", "/cartoes", { nome: textoAleatorio(), limiteTotal: valorAleatorio(), limiteUsado: chance(0.5) ? valorAleatorio() : 0,
                                     fechamento: escolher([1, 10, 31, 0, 32, "5", 5.5, null]), vencimento: escolher([1, 20, 31, 0, "x", null]) }]],
    [1, () => ["PUT", "/cartoes/" + algum(estado.cartoes), { nome: textoAleatorio(), limiteTotal: valorAleatorio(), limiteUsado: valorAleatorio(), fechamento: 10, vencimento: 20 }]],
    [1, () => ["DELETE", "/cartoes/" + algum(estado.cartoes)]],
    [4, () => { const c = estado.cartoes.length ? escolher(estado.cartoes) : { id: 1, limiteUsado: 1 };
               return ["POST", "/cartoes/" + (chance(0.9) ? c.id : algum(estado.cartoes)) + "/pagamentos",
                       { valor: chance(0.5) ? c.limiteUsado : valorAleatorio(), contaId: chance(0.9) ? algum(estado.contas) : escolher([null, "1", "x"]),
                         data: chance(0.7) ? dataAleatoria() : undefined }]; }],
    [2, () => { const pagos = estado.cartoes.flatMap((c) => c.pagamentos.map((p) => [c.id, p.id]));
               const [c, p] = pagos.length && chance(0.9) ? escolher(pagos) : [algum(estado.cartoes), escolher([0, 1, 9999, "x", 123456789012345])];
               return ["DELETE", "/cartoes/" + (chance(0.9) ? c : algum(estado.cartoes)) + "/pagamentos/" + p]; }],
    [1, () => ["PUT", "/categorias/" + escolher([...catsDesp, "salario", "nao_existe"]), { limiteMensal: valorAleatorio() }]],
    [2, () => ["POST", "/metas", meta()]],
    [1, () => ["PUT", "/metas/" + algum(estado.metas), meta()]],
    [2, () => { const id = algum(estado.metas);
               return escolher([["DELETE", "/metas/" + id], ["DELETE", "/metas/" + id, { confirmar: true }], ["DELETE", "/metas/" + id, { confirmar: escolher([false, 0, "", [], "sim"]) }],
                                ["DELETE", "/metas/" + id + "?confirmar=1"]]); }],
    [3, () => ["POST", "/metas/" + algum(estado.metas) + "/aportes", { valor: valorAleatorio(), contaId: chance(0.9) ? algum(estado.contas) : escolher([null, "1", "x"]) }]],
    [2, () => ["POST", "/compras-planejadas", planejada()]],
    [1, () => ["PUT", "/compras-planejadas/" + algum(estado.comprasPlanejadas), planejada()]],
    [1, () => ["POST", "/compras-planejadas/" + algum(estado.comprasPlanejadas) + "/alternar"]],
    [1, () => ["DELETE", "/compras-planejadas/" + algum(estado.comprasPlanejadas)]],
    [2, () => ["POST", "/compras-rapidas", { nome: textoAleatorio(), quantidade: escolher([1, 2, 6, 0, -1, "3", 2.5, null]) }]],
    [3, () => ["PUT", "/compras-rapidas/" + algum(estado.comprasRapidas), chance(0.6) ? { valorReal: valorAleatorio() } : { marcado: chance(0.6) }]],
    [1, () => ["DELETE", "/compras-rapidas/" + algum(estado.comprasRapidas)]],
    [1, () => ["POST", "/compras-rapidas/finalizar", { ...origem(), categoria: escolher([...catsDesp, null]), titulo: chance(0.5) ? textoAleatorio() : "" }]],
    [1, () => ["POST", "/sincronizar", {}]],
    [1, () => escolher([["GET", "/nada"], ["PATCH", "/contas/1", {}], ["POST", "/estado", {}], ["PUT", "/categorias/MAIUSCULA", { limiteMensal: 1 }]])],
  ];
  const soma = ops.reduce((s, [p]) => s + p, 0);
  let r = rnd() * soma;
  for (const [p, f] of ops) { if ((r -= p) < 0) return f(); }
  return ops[0][1]();
}

// ---------- comparação (exata: os dois guardam centavos inteiros)
function diferenca(a, b, caminho = "") {
  if (typeof a === "number" && typeof b === "number") return a === b ? null : `${caminho}: ${a} != ${b}`;
  if (a === null || b === null || typeof a !== "object" || typeof b !== "object") return a === b ? null : `${caminho}: ${JSON.stringify(a)} != ${JSON.stringify(b)}`;
  const chaves = new Set([...Object.keys(a), ...Object.keys(b)]);
  for (const k of chaves) { const d = diferenca(a[k], b[k], caminho + "." + k); if (d) return d; }
  return null;
}
function normalizar(estado) {
  const e = JSON.parse(JSON.stringify(estado));
  delete e.sincronizacao.configurada; // a demo sempre está "configurada"; o Python do teste não tem dados/pluggy.json
  if (e.sincronizacao.ultima) delete e.sincronizacao.ultima.quando;
  return e;
}

// ---------- execução
const inicial = await proxima();
if (JSON.stringify(inicial.esquema) !== JSON.stringify(ctx.__Seed.esquema)) {
  console.log("O esquema SQL da demo (js/data/demo-dados.js) é diferente do que o Alembic cria. Rode: py scripts/gerar_demo.py");
  process.exit(1);
}
Demo.usarTabelas(inicial.tabelas, inicial.esquema);
const contagem = {};
let falhas = 0;
let estado = Demo.atender("GET", "/estado").corpo;
for (let i = 1; i <= TOTAL; i++) {
  const [metodo, caminho, corpo] = gerar(estado);
  const coletado = caminho === "/sincronizar" ? Demo.coletarBancoExemplo() : undefined;
  const js = Demo.atender(metodo, caminho, corpo);
  const pyR = await pedirPy({ metodo, caminho, corpo: coletado || corpo });
  const chave = metodo + " " + caminho.replace(/\d+/g, ":id") + " → " + (js.status === 200 ? "ok" : "erro");
  contagem[chave] = (contagem[chave] || 0) + 1;
  const ehEstado = metodo === "GET" && js.status === 200 && pyR.status === 200;
  let d = js.status !== pyR.status ? `status ${js.status} != ${pyR.status}`
    : ehEstado ? diferenca(normalizar(js.corpo), normalizar(pyR.corpo), "resposta") : diferenca(js.corpo, pyR.corpo, "resposta");
  if (!d) {
    estado = Demo.atender("GET", "/estado").corpo;
    const estPy = (await pedirPy({ metodo: "GET", caminho: "/estado" })).corpo;
    d = diferenca(normalizar(estado), normalizar(estPy), "estado");
  }
  if (d) {
    falhas++;
    console.log(`\n#${i} ${metodo} ${caminho} ${JSON.stringify(corpo)}\n  demo:   ${js.status} ${JSON.stringify(js.corpo).slice(0, 200)}\n  python: ${pyR.status} ${JSON.stringify(pyR.corpo).slice(0, 200)}\n  diferença: ${d}`);
    if (falhas >= 5) break;
    { const t = await pedirPy({ tabelas: true }); Demo.usarTabelas(t.tabelas, t.esquema); } // volta a ficar igual ao Python e segue
    estado = Demo.atender("GET", "/estado").corpo;
  }
}
py.stdin.end();
const ok = Object.entries(contagem).filter(([k]) => k.endsWith("ok")).reduce((s, [, v]) => s + v, 0);
console.log(`\n${TOTAL} pedidos, ${ok} aceitos e ${TOTAL - ok} recusados, ${falhas} diferença(s) entre a demonstração e o servidor.`);
console.log(`Estado final: ${estado.contas.length} contas, ${estado.cartoes.length} cartões, ${estado.transacoes.length} transações, ${estado.metas.length} metas.`);
if (process.argv.includes("--detalhes")) console.table(contagem);
process.exit(falhas ? 1 : 0);
