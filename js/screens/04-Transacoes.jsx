/* ================= Tela 4: Transações ================= */
function TransacoesScreen({ contas, cartoes, categorias, transacoes, onAddTransacao, onUpdateTransacao, onDeleteTransacao }) {
  const [periodo, setPeriodo] = useState("30");
  const [fOrigem, setFOrigem] = useState("todas");
  const [fTipo, setFTipo] = useState("todas");
  const [fCategoria, setFCategoria] = useState("todas");
  const [modal, setModal] = useState(null);
  const cats = catMap(categorias);
  const originName = (t) => { const list = t.origemTipo === "conta" ? contas : cartoes; const item = list.find((x) => x.id === t.origemId); return item ? item.nome : "—"; };
  const filtered = useMemo(() => {
    const cutoff = new Date(); cutoff.setHours(0, 0, 0, 0); cutoff.setDate(cutoff.getDate() - Number(periodo));
    return transacoes.filter((t) => {
      const d = new Date(t.data + "T00:00:00");
      if (periodo !== "tudo" && d < cutoff) return false;
      if (fOrigem !== "todas" && t.origemTipo + ":" + t.origemId !== fOrigem) return false;
      if (fTipo !== "todas" && t.tipo !== fTipo) return false;
      if (fCategoria !== "todas" && t.categoria !== fCategoria) return false;
      return true;
    }).sort((a, b) => b.data.localeCompare(a.data) || b.id - a.id);
  }, [transacoes, periodo, fOrigem, fTipo, fCategoria]);
  return (
    <div className="flex flex-col gap-5">
      <div className="rounded-2xl border border-[#1E3D36] bg-[#12241F] p-4 flex flex-wrap items-center gap-2">
        <select value={periodo} onChange={(e) => setPeriodo(e.target.value)} className="bg-[#0D1917] border border-[#1E3D36] rounded-lg px-2.5 py-2 text-sm outline-none">
          <option value="7">Últimos 7 dias</option><option value="15">Últimos 15 dias</option><option value="30">Últimos 30 dias</option><option value="60">Últimos 60 dias</option><option value="90">Últimos 90 dias</option><option value="365">Último ano</option><option value="tudo">Todo o período</option>
        </select>
        <select value={fOrigem} onChange={(e) => setFOrigem(e.target.value)} className="bg-[#0D1917] border border-[#1E3D36] rounded-lg px-2.5 py-2 text-sm outline-none">
          <option value="todas">Todas as origens</option>
          <optgroup label="Contas">{contas.map((c) => <option key={"c" + c.id} value={"conta:" + c.id}>{c.nome}</option>)}</optgroup>
          <optgroup label="Cartões">{cartoes.map((c) => <option key={"k" + c.id} value={"cartao:" + c.id}>{c.nome}</option>)}</optgroup>
        </select>
        <select value={fTipo} onChange={(e) => setFTipo(e.target.value)} className="bg-[#0D1917] border border-[#1E3D36] rounded-lg px-2.5 py-2 text-sm outline-none">
          <option value="todas">Entradas e saídas</option><option value="income">Entradas</option><option value="expense">Saídas</option>
        </select>
        <select value={fCategoria} onChange={(e) => setFCategoria(e.target.value)} className="bg-[#0D1917] border border-[#1E3D36] rounded-lg px-2.5 py-2 text-sm outline-none">
          <option value="todas">Todas as categorias</option>
          {Object.entries(cats).map(([k, c]) => <option key={k} value={k}>{c.label}</option>)}
        </select>
        <button onClick={() => setModal("new")} className="ml-auto inline-flex items-center gap-2 rounded-xl bg-[#D4AF6A] text-[#0D1917] font-semibold text-sm px-4 py-2.5 hover:brightness-110 transition">
          <Icon name="plus" className="w-4 h-4" strokeWidth={2.2} /> Nova transação
        </button>
      </div>
      <div className="rounded-2xl border border-[#1E3D36] bg-[#12241F] p-2 divide-y divide-[#1E3D36]/60 max-h-[560px] overflow-y-auto">
        {filtered.map((t) => {
          const cat = cats[t.categoria] || { label: t.categoria, color: "#9AA5A3" };
          const positive = t.tipo === "income";
          return (
            <div key={t.id} className="flex items-center gap-3 px-3 py-3 hover:bg-white/[0.02] transition">
              <div className="flex-1 min-w-0">
                <div className="text-sm truncate">{t.titulo}</div>
                <div className="flex items-center gap-2 mt-1 flex-wrap text-xs text-[#F1E9D8]/50">
                  <span className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-full" style={{ background: cat.color }} />{cat.label}</span>
                  <span>· {formatDate(t.data)}</span><span>· {originName(t)}</span>
                </div>
              </div>
              <div className="text-sm font-semibold tabular-nums shrink-0" style={{ color: positive ? "#7FBFA0" : "#E0847F" }}>{positive ? "+" : "-"}{formatMoney(t.valor)}</div>
              <button onClick={() => setModal(t)} aria-label="Editar transação" className="text-[#F1E9D8]/40 hover:text-[#D4AF6A] transition p-1"><Icon name="pencil" className="w-4 h-4" /></button>
              <DeleteButton onConfirm={() => onDeleteTransacao(t)} />
            </div>
          );
        })}
        {filtered.length === 0 && <div className="p-5 text-sm text-[#F1E9D8]/40">Nenhuma transação no período selecionado.{transacoes.length > 0 && periodo !== "tudo" ? " Escolha \"Todo o período\" para ver as mais antigas." : ""}</div>}
      </div>
      {modal && <TransactionModal initial={modal === "new" ? null : modal} contas={contas} cartoes={cartoes} categorias={categorias} onClose={() => setModal(null)}
        onSave={async (data) => { const ok = modal === "new" ? await onAddTransacao(data) : await onUpdateTransacao(modal, data); if (ok) setModal(null); }} />}
    </div>
  );
}
