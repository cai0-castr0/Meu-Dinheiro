// Teste de fumaça da demo com a internet de verdade: nada é interceptado, então React, Babel,
// Tailwind e sql.js vêm dos CDNs, como para quem visita o site. (O e2e-navegador.mjs serve cópias
// locais dessas bibliotecas e não perceberia um endereço de CDN errado.)
//
//   node tests/fumaca-demo.mjs http://127.0.0.1:8098/Meu-Dinheiro/?demo=1      (antes do merge, no CI)
//   node tests/fumaca-demo.mjs https://cai0-castr0.github.io/Meu-Dinheiro/ <pasta do repositório>
//
// Com a pasta, espera até 10 min o GitHub Pages publicar: index.html e os js/ do site iguais aos dela.
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const RAIZ = path.join(path.dirname(fileURLToPath(import.meta.url)), "..");
const LIBS = process.env.LIBS || path.join(RAIZ, "node_modules");
const { chromium } = createRequire(path.join(LIBS, "x.js"))("playwright-core");
const CHROME = process.env.CHROME || ["/usr/bin/google-chrome", "C:/Program Files/Google/Chrome/Application/chrome.exe"].find(existsSync);
const [url, pasta] = process.argv.slice(2);
if (!url) { console.error("uso: node tests/fumaca-demo.mjs URL [pasta]"); process.exit(2); }
const TELAS = ["Visão geral", "Contas bancárias", "Cartões de crédito", "Transações", "Orçamento", "Metas financeiras", "Compras planejadas", "Lista rápida"];
const esperar = (cond, msg) => { if (!cond) throw new Error(msg); };

if (pasta) {
  const html = readFileSync(path.join(pasta, "index.html"), "utf8");
  const arquivos = ["index.html", ...[...html.matchAll(/src="(js\/[^"?]+)/g)].map((m) => m[1])];
  const fim = Date.now() + 10 * 60 * 1000;
  for (;;) {
    const diferentes = [];
    for (const a of arquivos) {
      const r = await fetch(new URL(a, url) + "?v=" + Date.now(), { cache: "no-store" }).catch(() => null);
      if (!r || !r.ok || (await r.text()) !== readFileSync(path.join(pasta, a), "utf8")) diferentes.push(a);
    }
    if (!diferentes.length) { console.log(`publicado: ${arquivos.length} arquivos do site iguais aos do repositório`); break; }
    esperar(Date.now() < fim, "o Pages não publicou esta versão em 10 min; diferentes: " + diferentes.slice(0, 5).join(", "));
    await new Promise((ok) => setTimeout(ok, 15000));
  }
}

const navegador = await chromium.launch({ executablePath: CHROME });
try {
  const pagina = await navegador.newPage();
  const erros = [], falhas = [];
  pagina.on("pageerror", (e) => erros.push(String(e)));
  pagina.on("console", (m) => { if (m.type() === "error" && !/favicon/.test(m.text() + m.location().url)) erros.push(m.text()); });
  pagina.on("requestfailed", (r) => falhas.push(r.url() + " " + r.failure()?.errorText));
  pagina.on("response", (r) => { if (r.status() >= 400 && !/favicon/.test(r.url())) falhas.push(r.status() + " " + r.url()); });
  const sites = new Set();
  pagina.on("request", (r) => { if (/^https?:/.test(r.url())) sites.add(new URL(r.url()).host); });
  await pagina.goto(url);
  await pagina.getByText("Demonstração com dados fictícios").waitFor({ timeout: 60000 });
  for (const tela of TELAS) {
    await pagina.locator("nav button", { hasText: tela }).click();
    await pagina.locator(".titulo-anim", { hasText: tela }).waitFor({ timeout: 10000 });
    esperar(!(await pagina.getByText("Esta tela encontrou um erro").count()), "a tela " + tela + " quebrou");
  }
  const antes = await pagina.evaluate(async () => (await api.estado()).transacoes.length);
  esperar(antes > 100, "a demo abriu com poucas transações: " + antes);
  await pagina.reload(); // o banco salvo no navegador abre de novo
  await pagina.getByText("Demonstração com dados fictícios").waitFor({ timeout: 60000 });
  esperar(await pagina.evaluate(async () => (await api.estado()).transacoes.length) === antes, "o banco mudou ao recarregar");
  esperar(!falhas.length, "pedidos que falharam: " + falhas.join(" | "));
  esperar(!erros.length, "erros no console: " + erros.join(" | "));
  console.log(`ok: demo abriu em ${url} com ${antes} transações, 8 telas, sem erros. Sites usados: ${[...sites].join(", ")}`);
} catch (e) {
  console.error("FALHOU: " + e.message);
  process.exitCode = 1;
} finally {
  await navegador.close();
}
