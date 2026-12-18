/* ================= categorias =================
   As categorias de despesa (e seus limites) ficam no banco, tabela categorias.
   Aqui ficam só as de receita, usadas para nome e cor na tela. */
const INCOME_CATEGORIES = {
  salario: { label: "Salário", color: "#7FBFA0" },
  freelance: { label: "Freelance", color: "#A7D9BE" },
  outros_r: { label: "Outros", color: "#CFCABA" },
};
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
