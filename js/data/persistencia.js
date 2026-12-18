/* ================= persistência ================= */
const STORAGE_KEY = "meuDinheiroDB_etapa1";
const SAVED = (function () {
  try { const raw = localStorage.getItem(STORAGE_KEY); return raw ? JSON.parse(raw) : null; } catch (e) { return null; }
})();
async function saveFile(filename, content, mime) {
  try {
    if (typeof window !== "undefined" && window.claude && window.claude.use) {
      const downloads = await window.claude.use("downloads");
      if (downloads) { await downloads.save({ filename, data: content }); return true; }
    }
  } catch (e) { /* cai para o download clássico */ }
  try {
    const blob = new Blob([content], { type: mime || "text/plain" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = filename;
    document.body.appendChild(a); a.click(); document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    return true;
  } catch (e2) { return false; }
}
