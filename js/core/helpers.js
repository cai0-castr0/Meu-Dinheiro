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
