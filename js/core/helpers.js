/* ================= helpers ================= */
/* Valor em reais. Negativo aparece com sinal: "-R$ 16.450,00". */
function formatMoney(v) {
  const n = Number(v) || 0;
  const texto = "R$ " + Math.abs(n).toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return n < -0.004 ? "-" + texto : texto;
}
function formatDate(iso) {
  if (!iso) return "—";
  const [y, m, d] = iso.split("-");
  return `${d}/${m}/${y}`;
}
/* Data de hoje no fuso do computador (toISOString usaria UTC e viraria o dia às 21h no Brasil). */
function todayISO() {
  const d = new Date();
  return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
}
function isCurrentMonth(iso) {
  const d = new Date(iso + "T00:00:00");
  const now = new Date();
  return d.getFullYear() === now.getFullYear() && d.getMonth() === now.getMonth();
}
function monthLabel() {
  const s = new Date().toLocaleDateString("pt-BR", { month: "long", year: "numeric" });
  return s.charAt(0).toUpperCase() + s.slice(1);
}
/* Lê um valor digitado pela pessoa. Aceita vírgula ou ponto nos centavos e
   ponto como separador de milhar: "13,40", "13.40", "1.234,56" e "1234.56" dão o número certo.
   Devolve NaN se não for um número. */
function parseValor(texto) {
  let s = String(texto ?? "").trim().replace(/R\$|\s/g, "");
  if (!s) return NaN;
  if (s.includes(",")) s = s.replace(/\./g, "").replace(",", ".");
  else if ((s.match(/\./g) || []).length > 1) s = s.replace(/\./g, "");
  if (!/^-?\d*\.?\d*$/.test(s) || !/\d/.test(s)) return NaN;
  return Number(s);
}
/* Número -> texto do campo, com vírgula: 13.4 -> "13,40". Vazio continua vazio. */
function valorParaCampo(v) {
  if (v === null || v === undefined || v === "") return "";
  const n = Number(v);
  return Number.isFinite(n) ? n.toFixed(2).replace(".", ",") : "";
}
/* "2026-12-21" -> "21/12/2026" e o caminho de volta. brParaISO devolve "" se a data não existir. */
function isoParaBR(iso) {
  if (!iso) return "";
  const [y, m, d] = iso.split("-");
  return d && m && y ? `${d}/${m}/${y}` : "";
}
function brParaISO(texto) {
  const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(String(texto || "").trim());
  if (!m) return "";
  const d = Number(m[1]), mes = Number(m[2]), a = Number(m[3]);
  const dt = new Date(a, mes - 1, d);
  if (a < 1900 || a > 2100 || dt.getFullYear() !== a || dt.getMonth() !== mes - 1 || dt.getDate() !== d) return "";
  return `${m[3]}-${m[2]}-${m[1]}`;
}
