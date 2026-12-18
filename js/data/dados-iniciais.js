/* ================= dados fictícios ================= */
const day = (d) => "2026-09-" + String(d).padStart(2, "0");
const INITIAL_CONTAS = [
  { id: 1, nome: "Nubank", saldo: 6480.5 },
  { id: 2, nome: "Itaú", saldo: 3200.0 },
  { id: 3, nome: "Dinheiro em espécie", saldo: 350.0 },
];
const INITIAL_CARTOES = [
  { id: 1, nome: "Nubank Ultravioleta", limiteTotal: 5000, limiteUsado: 3250.8, fechamento: 12, vencimento: 20 },
  { id: 2, nome: "Itaú Click", limiteTotal: 2500, limiteUsado: 640.0, fechamento: 5, vencimento: 15 },
];
const INITIAL_TRANSACOES = [
  { id: 1, titulo: "Salário", data: day(5), categoria: "salario", tipo: "income", valor: 6800.0, origemTipo: "conta", origemId: 1 },
  { id: 2, titulo: "Projeto freelance", data: day(8), categoria: "freelance", tipo: "income", valor: 1400.0, origemTipo: "conta", origemId: 1 },
  { id: 3, titulo: "Supermercado", data: day(3), categoria: "alimentacao", tipo: "expense", valor: 540.3, origemTipo: "cartao", origemId: 1 },
  { id: 4, titulo: "Uber / 99", data: day(4), categoria: "transporte", tipo: "expense", valor: 86.5, origemTipo: "cartao", origemId: 1 },
  { id: 5, titulo: "Cinema com amigos", data: day(6), categoria: "lazer", tipo: "expense", valor: 120.0, origemTipo: "cartao", origemId: 1 },
  { id: 6, titulo: "Aluguel", data: day(5), categoria: "moradia", tipo: "expense", valor: 1800.0, origemTipo: "conta", origemId: 1 },
  { id: 7, titulo: "Farmácia", data: day(9), categoria: "saude", tipo: "expense", valor: 95.4, origemTipo: "conta", origemId: 2 },
  { id: 8, titulo: "Curso online de inglês", data: day(10), categoria: "educacao", tipo: "expense", valor: 249.9, origemTipo: "cartao", origemId: 2 },
  { id: 9, titulo: "Loja de roupas", data: day(12), categoria: "compras", tipo: "expense", valor: 310.0, origemTipo: "cartao", origemId: 1 },
  { id: 10, titulo: "Conta de luz", data: day(7), categoria: "moradia", tipo: "expense", valor: 210.75, origemTipo: "conta", origemId: 1 },
  { id: 11, titulo: "Restaurante", data: day(14), categoria: "alimentacao", tipo: "expense", valor: 168.0, origemTipo: "cartao", origemId: 1 },
  { id: 12, titulo: "Gasolina", data: day(11), categoria: "transporte", tipo: "expense", valor: 220.0, origemTipo: "conta", origemId: 2 },
];
const INITIAL_METAS = [
  { id: 1, titulo: "Viagem para a praia", valorAlvo: 4000, valorAtual: 2350, categoria: "lazer", dataLimite: "2026-12-20", prioridade: "Alta", aportes: [{ data: "2026-08-10", valor: 1000 }, { data: "2026-09-05", valor: 1350 }] },
  { id: 2, titulo: "Reserva de emergência", valorAlvo: 15000, valorAtual: 9200, categoria: "outros", dataLimite: "2027-03-01", prioridade: "Alta", aportes: [{ data: "2026-07-01", valor: 4000 }, { data: "2026-08-01", valor: 2600 }, { data: "2026-09-01", valor: 2600 }] },
  { id: 3, titulo: "Notebook novo", valorAlvo: 6500, valorAtual: 3900, categoria: "compras", dataLimite: "2026-11-15", prioridade: "Média", aportes: [{ data: "2026-09-01", valor: 3900 }] },
  { id: 4, titulo: "Curso de especialização", valorAlvo: 2500, valorAtual: 800, categoria: "educacao", dataLimite: "2026-10-30", prioridade: "Baixa", aportes: [{ data: "2026-09-10", valor: 800 }] },
];
const INITIAL_COMPRAS_PLANEJADAS = [
  { id: 1, nome: "Fone de ouvido bluetooth", categoria: "compras", valorEstimado: 350, dataDesejada: "2026-09-30", prioridade: "Média", comprado: false },
  { id: 2, nome: "Cadeira de escritório", categoria: "compras", valorEstimado: 890, dataDesejada: "2026-10-15", prioridade: "Alta", comprado: false },
  { id: 3, nome: "Presente de aniversário (mãe)", categoria: "outros", valorEstimado: 200, dataDesejada: "2026-09-25", prioridade: "Alta", comprado: false },
  { id: 4, nome: "Livro — Pai Rico, Pai Pobre", categoria: "educacao", valorEstimado: 45, dataDesejada: "2026-10-05", prioridade: "Baixa", comprado: true },
  { id: 5, nome: "Air fryer", categoria: "compras", valorEstimado: 420, dataDesejada: "2026-11-20", prioridade: "Média", comprado: false },
  { id: 6, nome: "Tênis de corrida", categoria: "compras", valorEstimado: 550, dataDesejada: "2026-12-01", prioridade: "Baixa", comprado: false },
];
const INITIAL_COMPRAS_RAPIDAS = [
  { id: 1, nome: "Arroz", quantidade: 2, valorReal: 24.9, marcado: true },
  { id: 2, nome: "Feijão", quantidade: 1, valorReal: 8.5, marcado: true },
  { id: 3, nome: "Leite", quantidade: 6, valorReal: null, marcado: false },
  { id: 4, nome: "Café", quantidade: 1, valorReal: null, marcado: false },
  { id: 5, nome: "Frutas variadas", quantidade: 1, valorReal: 32.0, marcado: true },
];
