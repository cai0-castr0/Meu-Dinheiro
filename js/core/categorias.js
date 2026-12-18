/* ================= categorias ================= */
const INCOME_CATEGORIES = {
  salario: { label: "Salário", color: "#7FBFA0" },
  freelance: { label: "Freelance", color: "#A7D9BE" },
  outros_r: { label: "Outros", color: "#CFCABA" },
};
const INITIAL_CATEGORIAS = [
  { key: "moradia", label: "Moradia", color: "#D4AF6A", limiteMensal: 2200 },
  { key: "alimentacao", label: "Alimentação", color: "#E0847F", limiteMensal: 900 },
  { key: "compras", label: "Compras", color: "#B79AE0", limiteMensal: 400 },
  { key: "transporte", label: "Transporte", color: "#7FBFA0", limiteMensal: 350 },
  { key: "educacao", label: "Educação", color: "#6FC2C6", limiteMensal: 300 },
  { key: "lazer", label: "Lazer", color: "#8CA9D8", limiteMensal: 250 },
  { key: "saude", label: "Saúde", color: "#D98CB3", limiteMensal: 300 },
  { key: "outros", label: "Outros", color: "#9AA5A3", limiteMensal: 200 },
];
function catMap(categorias) {
  const map = { ...INCOME_CATEGORIES };
  categorias.forEach((c) => { map[c.key] = { label: c.label, color: c.color }; });
  return map;
}
function priorityStyle(p) {
  if (p === "Alta") return { background: "rgba(224,132,127,0.15)", color: "#E0847F" };
  if (p === "Média") return { background: "rgba(212,175,106,0.15)", color: "#D4AF6A" };
  return { background: "rgba(127,191,160,0.15)", color: "#7FBFA0" };
}
