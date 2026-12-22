// Teste no navegador (Chrome sem janela, via Playwright): abre o painel de verdade,
// clica pelas 8 telas e faz as ações principais, no modo pessoal (servidor Python)
// e no modo demonstração (como no GitHub Pages: só arquivos, sem servidor, com o
// banco SQLite rodando no navegador pelo sql.js).
//
// Uso:  npm i playwright-core   e depois   node tests/e2e-navegador.mjs
// Variáveis: CHROME=caminho do Chrome; LIBS=pasta node_modules com react, react-dom e
// @babel/standalone e sql.js (sem internet, o teste serve essas bibliotecas localmente).
import { spawn } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const AQUI = path.dirname(fileURLToPath(import.meta.url));
const RAIZ = path.join(AQUI, "..");
const LIBS = process.env.LIBS || path.join(RAIZ, "node_modules");
const require = createRequire(path.join(LIBS, "x.js"));
const { chromium } = require("playwright-core");
const CHROME = process.env.CHROME || ["/usr/bin/google-chrome", "C:/Program Files/Google/Chrome/Application/chrome.exe"].find(existsSync);
const PYTHON = process.env.PYTHON || (process.platform === "win32" ? "py" : "python3");

const resultados = [];
let falhas = 0;
async function passo(nome, fn) {
  const t0 = Date.now();
  try { await fn(); resultados.push(["ok", nome, Date.now() - t0]); }
  catch (e) { falhas++; resultados.push(["FALHOU", nome + " — " + String(e.message).split("\n")[0], Date.now() - t0]); }
}
const esperar = (cond, msg) => { if (!cond) throw new Error(msg); };

function subir(cmd, args, palavra) {
  return new Promise((resolve, reject) => {
    const p = spawn(cmd, args, { cwd: RAIZ, stdio: ["ignore", "pipe", "pipe"] });
    const ok = (d) => { if (String(d).includes(palavra)) resolve(p); };
    p.stdout.on("data", ok); p.stderr.on("data", ok);
    p.on("exit", (c) => reject(new Error(cmd + " saiu com " + c)));
    setTimeout(() => resolve(p), 4000);
  });
}

// Bibliotecas dos CDNs servidas localmente (o teste não depende de internet).
const CDN = {
  "react.production.min.js": "react/umd/react.production.min.js",
  "react-dom.production.min.js": "react-dom/umd/react-dom.production.min.js",
  "babel.min.js": "@babel/standalone/babel.min.js",
};
async function prepararPagina(contexto) {
  const pagina = await contexto.newPage();
  const erros = [];
  pagina.on("pageerror", (e) => erros.push(String(e)));
  pagina.on("console", (m) => { if (m.type() === "error" && !/favicon|ERR_|Failed to load resource/.test(m.text())) erros.push(m.text()); });
  await pagina.route(/cdn\.jsdelivr\.net\/npm\/sql\.js@[^/]+\/dist\//, (rota) => { // SQLite da demo (sql.js)
    const arquivo = rota.request().url().split("/dist/")[1];
    return rota.fulfill({ contentType: arquivo.endsWith(".wasm") ? "application/wasm" : "text/javascript",
                          body: readFileSync(path.join(LIBS, "sql.js/dist", arquivo)) });
  });
  await pagina.route(/cdnjs\.cloudflare\.com|cdn\.tailwindcss\.com|fonts\.(googleapis|gstatic)\.com/, (rota) => {
    const nome = Object.keys(CDN).find((n) => rota.request().url().endsWith(n));
    if (nome) return rota.fulfill({ contentType: "text/javascript", body: readFileSync(path.join(LIBS, CDN[nome])) });
    if (rota.request().url().includes("tailwind") && process.env.TAILWIND_CSS) // CSS gerado pelo Tailwind 3 a partir das mesmas classes
      return rota.fulfill({ contentType: "text/javascript", body: `document.head.insertAdjacentHTML("afterbegin", ${JSON.stringify("<style>" + readFileSync(process.env.TAILWIND_CSS, "utf8") + "</style>")});` });
    return rota.fulfill({ contentType: rota.request().url().includes("tailwind") ? "text/javascript" : "text/css", body: "" });
  });
  return { pagina, erros };
}
const TELAS = ["Visão geral", "Contas bancárias", "Cartões de crédito", "Transações", "Orçamento", "Metas financeiras", "Compras planejadas", "Lista rápida"];

async function percorrerTelas(pagina) {
  for (const tela of TELAS) {
    await pagina.locator("nav button", { hasText: tela }).click();
    await pagina.locator(".titulo-anim", { hasText: tela }).waitFor({ timeout: 5000 });
    esperar(!(await pagina.getByText("Esta tela encontrou um erro").count()), "a tela " + tela + " quebrou");
  }
}
async function novaTransacao(pagina, titulo, valor) {
  await pagina.locator("nav button", { hasText: "Transações" }).click();
  await pagina.getByRole("button", { name: "Nova transação" }).click();
  const modal = pagina.getByRole("dialog");
  await modal.locator("input").first().fill(titulo);
  await modal.getByPlaceholder("0,00").fill(valor);
  const salvar = modal.getByRole("button", { name: "Salvar" });
  await salvar.dblclick(); // clique duplo rápido: não pode lançar duas vezes
  await pagina.getByText("Transação adicionada.").waitFor({ timeout: 5000 });
}


// Acessibilidade: roda o axe-core (regras WCAG 2.1 A e AA) na página e devolve as violações
// sérias e críticas. Sem o pacote axe-core instalado, o passo é pulado.
const AXE = path.join(LIBS, "axe-core", "axe.min.js");
async function violacoesAxe(pagina, onde) {
  await pagina.addScriptTag({ path: AXE });
  const r = await pagina.evaluate(() => axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] }));
  return r.violations.filter((v) => ["serious", "critical"].includes(v.impact))
    .map((v) => `${onde}: ${v.id} (${v.impact}, ${v.nodes.length}x) ${v.nodes[0].target.join(" ")}`);
}

const navegador = await chromium.launch({ executablePath: CHROME, args: ["--host-resolver-rules=MAP caio-demo.github.io 127.0.0.1:8098"] });

// ------------------------------------------------------------------ modo pessoal
// API=v2 testa o modo pessoal com a API nova (py -m api); sem isso, com o servidor.py da v1.
const SERVIDOR_TESTE = process.env.API === "v2" ? "servidor_teste_v2.py" : "servidor_teste.py";
const servidor = await subir(PYTHON, [path.join("tests", SERVIDOR_TESTE), "8099"], "pronto");
await passo("Modo pessoal: abre sem erros e percorre as 8 telas", async () => {
  const ctx = await navegador.newContext();
  const { pagina, erros } = await prepararPagina(ctx);
  await pagina.goto("http://localhost:8099/");
  await pagina.locator(".titulo-anim", { hasText: "Visão geral" }).waitFor({ timeout: 15000 });
  esperar(!(await pagina.getByText("Demonstração com dados fictícios").count()), "faixa de demo apareceu no modo pessoal");
  await percorrerTelas(pagina);
  esperar(erros.length === 0, "erros no console: " + erros.join(" | "));
  await ctx.close();
});
await passo("Modo pessoal: lançar transação grava no SQLite uma vez só (clique duplo)", async () => {
  const ctx = await navegador.newContext();
  const { pagina } = await prepararPagina(ctx);
  await pagina.goto("http://localhost:8099/");
  await pagina.locator(".titulo-anim").first().waitFor({ timeout: 15000 });
  await novaTransacao(pagina, "Teste navegador pessoal", "12,34");
  const estado = await (await ctx.request.get("http://localhost:8099/api/estado")).json();
  const achadas = estado.transacoes.filter((t) => t.titulo === "Teste navegador pessoal");
  esperar(achadas.length === 1 && achadas[0].valor === 12.34, "esperava 1 transação de 12,34; veio " + JSON.stringify(achadas));
  await ctx.close();
});
await passo("Modo pessoal: sem exportar nem importar na interface", async () => {
  const ctx = await navegador.newContext();
  const { pagina } = await prepararPagina(ctx);
  await pagina.goto("http://localhost:8099/");
  await pagina.locator(".titulo-anim").first().waitFor({ timeout: 15000 });
  for (const tela of TELAS) {
    await pagina.locator("nav button", { hasText: tela }).click();
    const texto = (await pagina.locator("body").innerText()).toLowerCase();
    esperar(!/exportar|importar|\.sql\b|baixar dados/.test(texto), "achei exportar/importar na tela " + tela);
  }
  await ctx.close();
});
await passo("Modo pessoal: apagar meta com aporte devolve o dinheiro à conta", async () => {
  const ctx = await navegador.newContext();
  const { pagina } = await prepararPagina(ctx);
  await pagina.goto("http://localhost:8099/");
  await pagina.locator(".titulo-anim").first().waitFor({ timeout: 15000 });
  const r = await pagina.evaluate(async () => {
    const meta = await api.salvarMeta({ titulo: "Meta do teste", valorAlvo: 500, prioridade: "Alta" });
    const antes = (await api.estado()).contas[0];
    await api.aportarMeta(meta.id, 50, antes.id);
    const resposta = await api.apagarMeta(meta.id);
    const depois = (await api.estado()).contas.find((c) => c.id === antes.id);
    return { devolvido: resposta.devolvido, antes: antes.saldo, depois: depois.saldo };
  });
  esperar(r.devolvido === 50 && Math.abs(r.antes - r.depois) < 0.001, "meta não devolveu o aporte: " + JSON.stringify(r));
  await ctx.close();
});
await passo("Modo pessoal: pagar a fatura tira da conta, libera o limite, e dá para desfazer", async () => {
  const ctx = await navegador.newContext();
  const { pagina, erros } = await prepararPagina(ctx);
  await pagina.goto("http://localhost:8099/");
  await pagina.locator(".titulo-anim").first().waitFor({ timeout: 15000 });
  const ids = await pagina.evaluate(async () => {
    const conta = await api.salvarConta({ nome: "Conta da fatura", saldo: 100 });
    const cartao = await api.salvarCartao({ nome: "Cartão da fatura", limiteTotal: 1000, limiteUsado: 0, fechamento: 5, vencimento: 12 });
    await api.criarTransacao({ titulo: "Compra da fatura", data: todayISO(), categoria: "lazer", tipo: "expense", valor: 250, origemTipo: "cartao", origemId: cartao.id });
    return { conta: conta.id, cartao: cartao.id };
  });
  const ler = async () => { const e = await pagina.evaluate(() => api.estado());
    return { saldo: e.contas.find((c) => c.id === ids.conta).saldo, cartao: e.cartoes.find((c) => c.id === ids.cartao), transacoes: e.transacoes.length }; };
  await pagina.reload();
  await pagina.locator("nav button", { hasText: "Cartões de crédito" }).click();
  const antes = await ler();
  const quadro = pagina.locator("div.rounded-2xl.p-5", { hasText: "Fecha dia" }).filter({ hasText: "Cartão da fatura" });
  await quadro.getByRole("button", { name: "Pagar fatura" }).click();
  const modal = pagina.getByRole("dialog");
  await modal.getByLabel("Conta do pagamento").selectOption(String(ids.conta));
  esperar((await modal.getByLabel("Valor pago").inputValue()) === "250,00", "o valor não começou com o total utilizado");
  await modal.getByText("vai ficar com saldo negativo").waitFor({ timeout: 2000 });
  if (process.env.FOTOS) { await pagina.waitForTimeout(400); await pagina.screenshot({ path: path.join(process.env.FOTOS, "pagar-fatura.png") }); }
  await modal.getByRole("button", { name: "Salvar" }).dblclick();
  await pagina.getByText("Pagamento registrado").waitFor({ timeout: 5000 });
  let agora = await ler();
  esperar(agora.saldo === -150 && agora.cartao.limiteUsado === 0 && agora.cartao.pagamentos.length === 1, "pagamento errado: " + JSON.stringify(agora));
  esperar(agora.transacoes === antes.transacoes, "o pagamento virou uma transação");
  esperar(await quadro.getByRole("button", { name: "Pagar fatura" }).isDisabled(), "dá para pagar uma fatura zerada");
  await quadro.getByRole("button", { name: "Ver pagamentos (1)" }).click();
  const lista = quadro.getByRole("region");
  await lista.getByText("Conta da fatura").waitFor({ timeout: 2000 });
  await lista.getByRole("button", { name: "Excluir" }).click();
  await lista.getByRole("button", { name: "Confirmar" }).click();
  await pagina.getByText("Pagamento desfeito.").waitFor({ timeout: 5000 });
  agora = await ler();
  esperar(agora.saldo === 100 && agora.cartao.limiteUsado === 250 && agora.cartao.pagamentos.length === 0, "desfazer errado: " + JSON.stringify(agora));
  esperar(erros.length === 0, "erros no console: " + erros.join(" | "));
  await ctx.close();
});
servidor.kill();
await passo("Modo pessoal: servidor desligado mostra a tela de ajuda", async () => {
  const estatico = await subir(PYTHON, ["-m", "http.server", "8097", "--bind", "127.0.0.1"], "Serving");
  const ctx = await navegador.newContext();
  const { pagina } = await prepararPagina(ctx);
  await pagina.goto("http://localhost:8097/");
  await pagina.getByText("Não foi possível falar com o servidor").waitFor({ timeout: 15000 });
  await ctx.close();
  estatico.kill();
});

// ------------------------------------------- API em MODO=demo (login, como no docker compose)
const servidorDemo = await subir(PYTHON, [path.join("tests", "servidor_teste_v2.py"), "8096", "--demo"], "pronto");
await passo("API com login: entrar como visitante abre o painel com dados de exemplo", async () => {
  const ctx = await navegador.newContext();
  const { pagina, erros } = await prepararPagina(ctx);
  await pagina.goto("http://localhost:8096/");
  await pagina.getByRole("button", { name: "Entrar como visitante" }).waitFor({ timeout: 15000 });
  esperar(!(await pagina.getByText("Demonstração com dados fictícios").count()), "faixa da demo do navegador apareceu");
  await pagina.getByRole("button", { name: "Entrar como visitante" }).click();
  await pagina.locator(".titulo-anim", { hasText: "Visão geral" }).waitFor({ timeout: 15000 });
  await pagina.getByText("Você entrou como visitante").waitFor({ timeout: 5000 });
  await novaTransacao(pagina, "Compra do visitante", "10,00");
  await pagina.reload(); // a sessão continua depois de recarregar
  await pagina.locator("nav button", { hasText: "Transações" }).click();
  await pagina.getByText("Compra do visitante").first().waitFor({ timeout: 5000 });
  await pagina.getByRole("button", { name: "Sair" }).click();
  await pagina.getByRole("button", { name: "Entrar como visitante" }).waitFor({ timeout: 5000 });
  esperar(erros.length === 0, "erros no console: " + erros.join(" | "));
  await ctx.close();
});
await passo("API com login: criar conta, sair, senha errada e entrar de novo", async () => {
  const ctx = await navegador.newContext();
  const { pagina, erros } = await prepararPagina(ctx);
  await pagina.goto("http://localhost:8096/");
  await pagina.getByRole("tab", { name: "Criar conta" }).click();
  await pagina.getByLabel("Email").fill("teste-e2e@exemplo.com");
  await pagina.getByLabel("Senha").fill("senha-do-teste-123");
  await pagina.getByRole("button", { name: "Criar conta e entrar" }).click();
  await pagina.getByText("Conectado como teste-e2e@exemplo.com").waitFor({ timeout: 15000 });
  const estado = await pagina.evaluate(() => api.estado());
  esperar(estado.contas.length === 0 && estado.transacoes.length === 0, "conta nova não começou vazia");
  await pagina.getByRole("button", { name: "Sair" }).click();
  await pagina.getByLabel("Email").fill("teste-e2e@exemplo.com");
  await pagina.getByLabel("Senha").fill("senha-errada-000");
  await pagina.getByRole("button", { name: "Entrar", exact: true }).click();
  await pagina.getByText("Email ou senha incorretos.").waitFor({ timeout: 5000 });
  await pagina.getByLabel("Senha").fill("senha-do-teste-123");
  await pagina.getByRole("button", { name: "Entrar", exact: true }).click();
  await pagina.getByText("Conectado como teste-e2e@exemplo.com").waitFor({ timeout: 15000 });
  await pagina.evaluate(() => localStorage.setItem("meuDinheiroSessao", JSON.stringify({ token: "vencido.ou.falso" })));
  await pagina.reload(); // token inválido: volta para a tela de entrar, sem quebrar
  await pagina.getByRole("button", { name: "Entrar como visitante" }).waitFor({ timeout: 15000 });
  esperar(erros.length === 0, "erros no console: " + erros.join(" | "));
  await ctx.close();
});
if (existsSync(AXE)) await passo("Acessibilidade (axe, WCAG 2.1 AA): tela de entrar sem violações sérias", async () => {
  const ctx = await navegador.newContext();
  const { pagina } = await prepararPagina(ctx);
  await pagina.goto("http://localhost:8096/");
  await pagina.getByRole("button", { name: "Entrar como visitante" }).waitFor({ timeout: 15000 });
  const v = [...await violacoesAxe(pagina, "entrar")];
  await pagina.getByRole("tab", { name: "Criar conta" }).click();
  v.push(...await violacoesAxe(pagina, "criar conta"));
  esperar(v.length === 0, v.join(" | "));
  await ctx.close();
});
servidorDemo.kill();

// --------------------------------------------- modo demonstração (como no GitHub Pages)
const pages = await subir(PYTHON, ["-m", "http.server", "8098", "--bind", "127.0.0.1"], "Serving");
const URL_DEMO = "http://caio-demo.github.io/";
await passo("Demo: abre só com arquivos estáticos, mostra a faixa e percorre as 8 telas", async () => {
  const ctx = await navegador.newContext();
  const { pagina, erros } = await prepararPagina(ctx);
  await pagina.goto(URL_DEMO);
  await pagina.getByText("Demonstração com dados fictícios").waitFor({ timeout: 15000 });
  await percorrerTelas(pagina);
  esperar(erros.length === 0, "erros no console: " + erros.join(" | "));
  await ctx.close();
});
await passo("Demo: o que muda fica salvo no navegador e 'Restaurar' volta ao começo", async () => {
  const ctx = await navegador.newContext();
  const { pagina } = await prepararPagina(ctx);
  await pagina.goto(URL_DEMO);
  await pagina.getByText("Demonstração com dados fictícios").waitFor({ timeout: 15000 });
  await novaTransacao(pagina, "Compra da demonstração", "99,90");
  await pagina.reload();
  await pagina.locator("nav button", { hasText: "Transações" }).click();
  await pagina.getByText("Compra da demonstração").first().waitFor({ timeout: 5000 });
  await pagina.getByRole("button", { name: "Restaurar dados de exemplo" }).click();
  await pagina.getByText("Dados de exemplo restaurados.").waitFor({ timeout: 5000 });
  esperar((await pagina.getByText("Compra da demonstração").count()) === 0, "a transação continuou depois de restaurar");
  await ctx.close();
});
await passo("Demo: sincronização com o banco fictício entra uma vez só", async () => {
  const ctx = await navegador.newContext();
  const { pagina } = await prepararPagina(ctx);
  await pagina.goto(URL_DEMO);
  await pagina.locator("nav button", { hasText: "Contas bancárias" }).click();
  await pagina.getByRole("button", { name: "Sincronizar" }).click();
  await pagina.getByText(/Sincronizado\. \d+ transaç(ão|ões) novas?\./).waitFor({ timeout: 8000 });
  await pagina.getByText("Banco Exemplo · Conta corrente").first().waitFor();
  await pagina.getByRole("button", { name: "Sincronizar" }).click();
  await pagina.getByText("Sincronizado. Nenhuma transação nova.").waitFor({ timeout: 8000 });
  await ctx.close();
});
await passo("Demo: nenhum pedido sai para /api nem para outro site além das bibliotecas", async () => {
  const ctx = await navegador.newContext();
  const { pagina } = await prepararPagina(ctx);
  const pedidos = [];
  pagina.on("request", (r) => pedidos.push(r.url()));
  await pagina.goto(URL_DEMO);
  await pagina.getByText("Demonstração com dados fictícios").waitFor({ timeout: 15000 });
  await novaTransacao(pagina, "Rede", "1,00");
  const estranhos = pedidos.filter((u) => u.includes("/api/") || !/caio-demo\.github\.io|cdnjs\.cloudflare\.com|cdn\.jsdelivr\.net\/npm\/sql\.js@|cdn\.tailwindcss\.com|fonts\.(googleapis|gstatic)\.com|^data:/.test(u));
  esperar(estranhos.length === 0, "pedidos inesperados: " + estranhos.join(", "));
  await ctx.close();
});
await passo("Demo: celular (390 px) abre o menu e troca de tela", async () => {
  const ctx = await navegador.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  const { pagina, erros } = await prepararPagina(ctx);
  await pagina.goto(URL_DEMO);
  await pagina.getByText("Demonstração com dados fictícios").waitFor({ timeout: 15000 });
  await pagina.getByRole("button", { name: "Abrir menu" }).click();
  await pagina.locator("nav button", { hasText: "Metas financeiras" }).click();
  await pagina.locator(".titulo-anim", { hasText: "Metas financeiras" }).waitFor();
  const largura = await pagina.evaluate(() => document.documentElement.scrollWidth);
  esperar(largura <= 392, "a página ficou mais larga que a tela: " + largura + "px");
  esperar(erros.length === 0, "erros no console: " + erros.join(" | "));
  await ctx.close();
});
await passo("Demo: dados do seed com 2 anos, o último mês é o mês atual", async () => {
  const ctx = await navegador.newContext();
  const { pagina } = await prepararPagina(ctx);
  await pagina.goto(URL_DEMO);
  await pagina.getByText("Demonstração com dados fictícios").waitFor({ timeout: 15000 });
  const estado = await pagina.evaluate(() => demoRequisicao("GET", "/estado"));
  const datas = estado.transacoes.map((t) => t.data).sort();
  const hoje = await pagina.evaluate(() => todayISO());
  esperar(estado.contas.some((c) => c.nome === "Banco Aurora (corrente)"), "contas do seed não apareceram");
  esperar(datas[datas.length - 1] <= hoje, "transação no futuro: " + datas[datas.length - 1]);
  esperar(datas[datas.length - 1].slice(0, 7) === hoje.slice(0, 7) || Number(hoje.slice(8)) <= 3, "o mês atual ficou sem transações");
  esperar(datas[0] < hoje.slice(0, 4) - 1 + hoje.slice(4), "menos de 2 anos de dados: " + datas[0]);
  for (const m of estado.metas) esperar(Math.abs(m.valorAtual - m.aportes.reduce((s, a) => s + a.valor, 0)) < 0.01, "meta incoerente: " + m.titulo);
  await ctx.close();
});
await passo("Demo: o banco é um SQLite de verdade no navegador (esquema da API v2) e substitui o formato antigo", async () => {
  const ctx = await navegador.newContext();
  const { pagina, erros } = await prepararPagina(ctx);
  await pagina.addInitScript(() => { if (!sessionStorage.getItem("ja")) { sessionStorage.setItem("ja", "1");
    localStorage.setItem("meuDinheiroDemo_v2", JSON.stringify({ contas: [] })); } }); // demo salva no formato de antes
  await pagina.goto(URL_DEMO);
  await pagina.getByText("Demonstração com dados fictícios").waitFor({ timeout: 15000 });
  await novaTransacao(pagina, "Gravada no SQLite", "12,34");
  const info = await pagina.evaluate(() => ({
    antigo: localStorage.getItem("meuDinheiroDemo_v2"),
    cabecalho: atob((localStorage.getItem("meuDinheiroDemo_v4") || "").slice(0, 20)).slice(0, 15),
    colunas: Object.keys(Demo.tabelas().transacoes[0]),
  }));
  esperar(info.antigo === null, "a chave antiga da demo continuou no localStorage");
  esperar(info.cabecalho === "SQLite format 3", "o que ficou salvo não é um arquivo SQLite: " + info.cabecalho);
  esperar(info.colunas.includes("valor_centavos"), "tabela sem as colunas da v2: " + info.colunas.join(","));
  await pagina.reload();
  await pagina.getByText("Demonstração com dados fictícios").waitFor({ timeout: 15000 });
  await pagina.locator("nav button", { hasText: "Transações" }).click();
  await pagina.getByText("Gravada no SQLite").first().waitFor({ timeout: 5000 });
  esperar(erros.length === 0, "erros no console: " + erros.join(" | "));
  await ctx.close();
});
await passo("Demo: sem acesso ao sql.js mostra um aviso claro (e não o do servidor local)", async () => {
  const ctx = await navegador.newContext();
  const { pagina } = await prepararPagina(ctx);
  await pagina.route(/cdn\.jsdelivr\.net/, (rota) => rota.abort());
  await pagina.goto(URL_DEMO);
  await pagina.getByText("Não foi possível abrir a demonstração").waitFor({ timeout: 15000 });
  esperar(!(await pagina.getByText("py servidor.py").count()), "mandou o visitante rodar o servidor");
  await ctx.close();
});
await passo("Transações: filtro por intervalo de datas", async () => {
  const ctx = await navegador.newContext();
  const { pagina, erros } = await prepararPagina(ctx);
  await pagina.goto(URL_DEMO);
  await pagina.getByText("Demonstração com dados fictícios").waitFor({ timeout: 15000 });
  await pagina.locator("nav button", { hasText: "Transações" }).click();
  await pagina.locator("select").first().selectOption("intervalo");
  const caixa = pagina.getByLabel("Intervalo de datas");
  const campos = caixa.getByPlaceholder("DD/MM/AAAA");
  const hoje = await pagina.evaluate(() => todayISO());
  const ano = Number(hoje.slice(0, 4)) - 1;
  await campos.nth(0).fill(`0103${ano}`);
  await campos.nth(1).fill(`3103${ano}`);
  await pagina.waitForTimeout(300);
  const datas = await pagina.locator("[data-data]").evaluateAll((els) => els.map((e) => e.dataset.data));
  const fora = datas.filter((d) => d < `${ano}-03-01` || d > `${ano}-03-31`);
  esperar(datas.length > 0, "nenhuma linha na lista");
  esperar(fora.length === 0, "datas fora do intervalo: " + fora.slice(0, 3).join(", "));
  await campos.nth(0).fill(`3103${ano}`);
  await campos.nth(1).fill(`0103${ano}`);
  await caixa.getByText("A data inicial é depois da final.").waitFor({ timeout: 3000 });
  esperar(erros.length === 0, "erros no console: " + erros.join(" | "));
  await ctx.close();
});
if (existsSync(AXE)) await passo("Acessibilidade (axe, WCAG 2.1 AA): as 8 telas da demo sem violações sérias (computador e celular)", async () => {
  const v = [];
  for (const [nome, viewport] of [["pc", { width: 1366, height: 900 }], ["celular", { width: 390, height: 844 }]]) {
    const ctx = await navegador.newContext({ viewport });
    const { pagina } = await prepararPagina(ctx);
    await pagina.goto(URL_DEMO);
    await pagina.getByText("Demonstração com dados fictícios").waitFor({ timeout: 15000 });
    for (const tela of TELAS) {
      if (nome === "celular") await pagina.getByRole("button", { name: "Abrir menu" }).click();
      await pagina.locator("nav button", { hasText: tela }).click();
      await pagina.locator(".titulo-anim", { hasText: tela }).waitFor({ timeout: 5000 });
      await pagina.mouse.move(0, 0);
      await pagina.waitForTimeout(400);
      v.push(...await violacoesAxe(pagina, `${tela} (${nome})`));
      const pagamentos = pagina.getByRole("button", { name: /Ver pagamentos/ }); // histórico aberto na tela de Cartões
      if (await pagamentos.count()) { await pagamentos.first().click(); await pagina.waitForTimeout(200); v.push(...await violacoesAxe(pagina, `${tela} (${nome}, pagamentos)`));
        await pagina.getByRole("button", { name: "Pagar fatura" }).first().click(); await pagina.waitForTimeout(300); v.push(...await violacoesAxe(pagina, `${tela} (${nome}, pagar fatura)`));
        await pagina.keyboard.press("Escape"); }
      const legenda = pagina.locator("div.text-xs:has(> span.w-9)"); // legenda dos gráficos: com o mouse em cima, as outras se apagam
      if (await legenda.count()) {
        await legenda.first().hover();
        await pagina.waitForTimeout(300);
        v.push(...await violacoesAxe(pagina, `${tela} (${nome}, mouse na legenda)`));
      }
    }
    await ctx.close();
  }
  esperar(v.length === 0, v.join(" | "));
});
if (process.env.FOTOS) await passo("Demo: fotos de todas as telas (computador e celular) em " + process.env.FOTOS, async () => {
  for (const [nome, viewport] of [["pc", { width: 1366, height: 900 }], ["celular", { width: 390, height: 844 }]]) {
    const ctx = await navegador.newContext({ viewport, deviceScaleFactor: 1 });
    const { pagina } = await prepararPagina(ctx);
    await pagina.goto(URL_DEMO);
    await pagina.getByText("Demonstração com dados fictícios").waitFor({ timeout: 15000 });
    for (const [i, tela] of TELAS.entries()) {
      if (nome === "celular") await pagina.getByRole("button", { name: "Abrir menu" }).click();
      await pagina.locator("nav button", { hasText: tela }).click();
      await pagina.waitForTimeout(900);
      const largura = await pagina.evaluate(() => document.documentElement.scrollWidth);
      esperar(largura <= viewport.width + 2, `${tela} (${nome}) ficou mais larga que a tela: ${largura}px`);
      await pagina.screenshot({ path: path.join(process.env.FOTOS, `${nome}-${i + 1}.png`), fullPage: true });
    }
    await ctx.close();
  }
});
pages.kill();
await navegador.close();

for (const [s, n, ms] of resultados) console.log(`${s.padEnd(7)} ${n} (${ms} ms)`);
console.log(`\n${resultados.length - falhas} de ${resultados.length} passaram.`);
process.exit(falhas ? 1 : 0);
