/* ================= Tela 7: Compras planejadas ================= */
function PlannedItemModal({ initial, categorias, onClose, onSave }) {
  const [nome, setNome] = useState(initial?.nome || "");
  const [categoria, setCategoria] = useState(initial?.categoria || categorias[0].key);
  const [valorEstimado, setValorEstimado] = useState(initial && initial.valorEstimado != null ? String(initial.valorEstimado) : "");
  const [dataDesejada, setDataDesejada] = useState(initial?.dataDesejada || todayISO());
  const [prioridade, setPrioridade] = useState(initial?.prioridade || "Média");
  const [error, setError] = useState("");
  const [enviando, enviar] = useEnvio();
  const submit = () => {
    const v = parseFloat(String(valorEstimado).replace(",", "."));
    if (!nome.trim()) { setError("Informe o nome do item."); return; }
    if (!(v > 0)) { setError("Informe um valor estimado válido."); return; }
    enviar(() => onSave({ id: initial?.id, nome: nome.trim(), categoria, valorEstimado: v, dataDesejada, prioridade, comprado: initial?.comprado || false }));
  };
  return (
    <ModalShell title={initial ? "Editar item" : "Novo item planejado"} onClose={onClose}>
      <Field label="Nome do item"><input autoFocus value={nome} onChange={(e) => setNome(e.target.value)} className={INPUT_CLS} /></Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Categoria"><select value={categoria} onChange={(e) => setCategoria(e.target.value)} className={INPUT_CLS}>{categorias.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}</select></Field>
        <Field label="Valor estimado"><input type="number" step="0.01" value={valorEstimado} onChange={(e) => setValorEstimado(e.target.value)} className={INPUT_CLS + " tabular-nums"} /></Field>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Data desejada"><input type="date" value={dataDesejada} onChange={(e) => setDataDesejada(e.target.value)} className={INPUT_CLS} /></Field>
        <Field label="Prioridade"><select value={prioridade} onChange={(e) => setPrioridade(e.target.value)} className={INPUT_CLS}><option>Alta</option><option>Média</option><option>Baixa</option></select></Field>
      </div>
      {error && <div className="text-xs text-[#E0847F] mb-3">{error}</div>}
      <BotoesModal onClose={onClose} onSalvar={submit} enviando={enviando} />
    </ModalShell>
  );
}
function ComprasPlanejadasScreen({ comprasPlanejadas, categorias, onSaveItem, onDeleteItem, onToggleComprado }) {
  const [modal, setModal] = useState(null);
  const cats = catMap(categorias);
  const pendentes = comprasPlanejadas.filter((it) => !it.comprado);
  const valorDe = (it) => Number(it.valorEstimado) || 0;
  const porPrioridade = ["Alta", "Média", "Baixa"].map((p) => ({ rotulo: "Prioridade " + p.toLowerCase(), cor: CORES_PRIORIDADE[p], valor: pendentes.filter((it) => it.prioridade === p).reduce((s, it) => s + valorDe(it), 0) }));
  const jaComprado = comprasPlanejadas.filter((it) => it.comprado).reduce((s, it) => s + valorDe(it), 0);
  // pendentes por mês desejado: atrasadas, este mês e os 4 seguintes, e o resto
  const agenda = useMemo(() => {
    const hoje = new Date();
    const meses = Array.from({ length: 5 }, (_, i) => { const d = new Date(hoje.getFullYear(), hoje.getMonth() + i, 1); return { chave: chaveMes(d), rotulo: MESES_CURTOS[d.getMonth()], titulo: nomeMes(d) }; });
    const grupos = [{ rotulo: "atrasadas", titulo: "Antes deste mês", valores: [0] }, ...meses.map((m) => ({ ...m, valores: [0] })), { rotulo: "depois", titulo: "Mais tarde ou sem data", valores: [0] }];
    comprasPlanejadas.filter((it) => !it.comprado).forEach((it) => {
      const m = it.dataDesejada ? it.dataDesejada.slice(0, 7) : null;
      let i = grupos.length - 1;
      if (m && m < meses[0].chave) i = 0;
      else { const k = meses.findIndex((x) => x.chave === m); if (k >= 0) i = k + 1; }
      grupos[i].valores[0] += Number(it.valorEstimado) || 0;
    });
    return grupos;
  }, [comprasPlanejadas]);
  const sorted = useMemo(() => [...comprasPlanejadas].sort((a, b) => Number(a.comprado) - Number(b.comprado) || (a.dataDesejada || "9999-12-31").localeCompare(b.dataDesejada || "9999-12-31")), [comprasPlanejadas]);
  return (
    <div className="flex flex-col gap-5">
      <div className="flex justify-end">
        <button onClick={() => setModal("new")} className="inline-flex items-center gap-2 rounded-xl bg-[#D4AF6A] text-[#0D1917] font-semibold text-sm px-4 py-2.5 hover:brightness-110 transition">
          <Icon name="plus" className="w-4 h-4" strokeWidth={2.2} /> Novo item
        </button>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Painel titulo="Quanto falta comprar" subtitulo={pendentes.length + " " + (pendentes.length === 1 ? "item pendente" : "itens pendentes") + " · " + formatMoney(jaComprado) + " já comprados"}>
          <BarraSegmentada segmentos={porPrioridade} titulo="Valor pendente por prioridade" vazio="Nenhuma compra pendente." />
        </Painel>
        <Painel titulo="Quando o dinheiro vai sair" subtitulo="Valor pendente pela data desejada">
          <GraficoColunas grupos={agenda} series={[{ nome: "Valor estimado", cor: COR_OURO }]} titulo="Valor pendente por mês desejado" vazio="Nenhuma compra pendente." />
        </Painel>
      </div>
      <div className="rounded-2xl border border-[#1E3D36] bg-[#12241F] divide-y divide-[#1E3D36]/60">
        {sorted.map((it) => {
          const cat = cats[it.categoria] || { label: it.categoria, color: "#9AA5A3" };
          const pStyle = priorityStyle(it.prioridade);
          return (
            <div key={it.id} className={"flex items-center gap-3 p-4" + (it.comprado ? " opacity-[0.45]" : "")}>
              <button onClick={() => onToggleComprado(it.id)} className={"w-5 h-5 rounded-md border flex items-center justify-center shrink-0 transition " + (it.comprado ? "bg-[#7FBFA0] border-[#7FBFA0] text-[#0D1917]" : "border-[#1E3D36] text-transparent")}>
                <Icon name="check" className="w-3.5 h-3.5" strokeWidth={2.4} />
              </button>
              <div className="flex-1 min-w-0">
                <div className={"text-sm truncate" + (it.comprado ? " line-through" : "")}>{it.nome}</div>
                <div className="flex items-center gap-2 mt-1 flex-wrap text-xs text-[#F1E9D8]/50">
                  <span className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-full" style={{ background: cat.color }} />{cat.label}</span>
                  <span>· {it.dataDesejada ? "até " + formatDate(it.dataDesejada) : "sem data"}</span>
                  <span className="text-[10px] font-medium rounded-full px-2 py-0.5" style={pStyle}>{it.prioridade}</span>
                </div>
              </div>
              <div className="text-sm font-medium tabular-nums shrink-0">{it.valorEstimado == null ? "—" : formatMoney(it.valorEstimado)}</div>
              <button onClick={() => setModal(it)} aria-label="Editar item" className="text-[#F1E9D8]/40 hover:text-[#D4AF6A] transition p-1"><Icon name="pencil" className="w-4 h-4" /></button>
              <DeleteButton onConfirm={() => onDeleteItem(it.id)} />
            </div>
          );
        })}
        {sorted.length === 0 && <div className="p-5 text-sm text-[#F1E9D8]/40">Nenhum item planejado.</div>}
      </div>
      {modal && <PlannedItemModal initial={modal === "new" ? null : modal} categorias={categorias} onClose={() => setModal(null)} onSave={async (d) => { if (await onSaveItem(d)) setModal(null); }} />}
    </div>
  );
}
