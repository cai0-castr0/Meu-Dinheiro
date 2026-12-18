/* ================= Transação (criar / editar) ================= */
function TransactionModal({ initial, contas, cartoes, categorias, onClose, onSave }) {
  const [tipo, setTipo] = useState(initial?.tipo || "expense");
  const [titulo, setTitulo] = useState(initial?.titulo || "");
  const [valor, setValor] = useState(initial ? String(initial.valor) : "");
  const [data, setData] = useState(initial?.data || todayISO());
  const [categoria, setCategoria] = useState(initial?.categoria || categorias[0].key);
  const [origem, setOrigem] = useState(initial ? initial.origemTipo + ":" + initial.origemId : (contas[0] ? "conta:" + contas[0].id : ""));
  const [error, setError] = useState("");
  const catOptions = tipo === "income" ? INCOME_CATEGORIES : Object.fromEntries(categorias.map((c) => [c.key, c]));
  const changeTipo = (t) => {
    setTipo(t);
    setCategoria(t === "income" ? Object.keys(INCOME_CATEGORIES)[0] : categorias[0].key);
    if (t === "income" && origem.startsWith("cartao") && contas[0]) setOrigem("conta:" + contas[0].id);
  };
  const submit = () => {
    const parsed = parseFloat(String(valor).replace(",", "."));
    if (!titulo.trim()) { setError("Informe um título."); return; }
    if (!(parsed > 0)) { setError("Informe um valor válido."); return; }
    if (!origem) { setError("Selecione uma conta ou cartão."); return; }
    const [origemTipo, idStr] = origem.split(":");
    onSave({ titulo: titulo.trim(), valor: parsed, data, categoria, tipo, origemTipo, origemId: Number(idStr) });
  };
  return (
    <ModalShell title={initial ? "Editar transação" : "Nova transação"} onClose={onClose}>
      <div className="grid grid-cols-2 gap-2 mb-4">
        {["expense", "income"].map((t) => (
          <button key={t} onClick={() => changeTipo(t)}
                  className={"rounded-xl py-2.5 text-sm font-medium border transition " + (tipo === t ? (t === "income" ? "bg-[#7FBFA0]/15 border-[#7FBFA0]/50 text-[#7FBFA0]" : "bg-[#E0847F]/15 border-[#E0847F]/50 text-[#E0847F]") : "border-[#1E3D36] text-[#F1E9D8]/50")}>
            {t === "income" ? "Receita" : "Despesa"}
          </button>
        ))}
      </div>
      <Field label="Título"><input autoFocus value={titulo} onChange={(e) => setTitulo(e.target.value)} className={INPUT_CLS} /></Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Valor"><input type="number" step="0.01" value={valor} onChange={(e) => setValor(e.target.value)} className={INPUT_CLS + " tabular-nums"} /></Field>
        <Field label="Data"><input type="date" value={data} onChange={(e) => setData(e.target.value)} className={INPUT_CLS} /></Field>
      </div>
      <Field label="Categoria"><select value={categoria} onChange={(e) => setCategoria(e.target.value)} className={INPUT_CLS}>{Object.entries(catOptions).map(([k, c]) => <option key={k} value={k}>{c.label}</option>)}</select></Field>
      <Field label={tipo === "income" ? "Conta de destino" : "Pago com"}><OrigemSelect value={origem} onChange={setOrigem} contas={contas} cartoes={cartoes} allowCartao={tipo === "expense"} /></Field>
      {error && <div className="text-xs text-[#E0847F] mb-3">{error}</div>}
      <div className="flex items-center gap-2 mt-2">
        <button onClick={onClose} className="flex-1 rounded-xl py-2.5 text-sm font-medium border border-[#1E3D36] text-[#F1E9D8]/70">Cancelar</button>
        <button onClick={submit} className="flex-1 rounded-xl py-2.5 text-sm font-semibold bg-[#D4AF6A] text-[#0D1917] hover:brightness-110 transition">Salvar</button>
      </div>
    </ModalShell>
  );
}
