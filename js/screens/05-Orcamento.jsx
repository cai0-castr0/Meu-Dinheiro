/* ================= Tela 5: Orçamento ================= */
function CategoriaRow({ categoria, gasto, onSave }) {
  const [editing, setEditing] = useState(false);
  const [input, setInput] = useState("");
  const pct = categoria.limiteMensal > 0 ? (gasto / categoria.limiteMensal) * 100 : 0;
  const over = pct >= 100;
  const color = over ? "#E0847F" : pct >= 80 ? "#E0A75E" : categoria.color;
  const start = () => { setInput(String(categoria.limiteMensal)); setEditing(true); };
  const save = () => { const p = parseFloat(String(input).replace(",", ".")); if (p >= 0) onSave(categoria.key, p); setEditing(false); };
  return (
    <div className="p-5">
      <div className="flex items-center justify-between mb-2 flex-wrap gap-2">
        <span className="flex items-center gap-2 text-sm font-medium"><span className="w-2.5 h-2.5 rounded-full" style={{ background: categoria.color }} />{categoria.label}</span>
        <div className="flex items-center gap-2 text-sm">
          <span className="tabular-nums" style={{ color: over ? "#E0847F" : undefined }}>{formatMoney(gasto)}</span>
          <span className="text-[#F1E9D8]/40">de</span>
          {editing ? (
            <span className="flex items-center gap-1">
              <input autoFocus type="number" step="0.01" value={input} onChange={(e) => setInput(e.target.value)} onKeyDown={(e) => e.key === "Enter" && save()}
                     className="w-24 bg-[#0D1917] border border-[#D4AF6A]/50 rounded-lg px-2 py-1 text-sm tabular-nums outline-none" />
              <button onClick={save} className="text-[#7FBFA0] p-1"><Icon name="check" className="w-4 h-4" /></button>
              <button onClick={() => setEditing(false)} className="text-[#F1E9D8]/50 p-1"><Icon name="x" className="w-4 h-4" /></button>
            </span>
          ) : (
            <span className="flex items-center gap-1.5 tabular-nums">{formatMoney(categoria.limiteMensal)}<button onClick={start} aria-label="Editar teto de gastos" className="text-[#F1E9D8]/40 hover:text-[#D4AF6A] transition"><Icon name="pencil" className="w-3.5 h-3.5" /></button></span>
          )}
        </div>
      </div>
      <ProgressBar pct={pct} color={color} />
      {over ? (
        <div className="mt-1.5 text-xs text-[#E0847F]">Orçamento estourado em {formatMoney(gasto - categoria.limiteMensal)}</div>
      ) : (
        <div className="mt-1.5 text-xs text-[#F1E9D8]/40">{Math.round(pct)}% do teto utilizado</div>
      )}
    </div>
  );
}
function OrcamentoScreen({ categorias, transacoes, onUpdateLimite }) {
  const gastoPorCategoria = useMemo(() => {
    const totals = {};
    transacoes.filter((t) => t.tipo === "expense" && isCurrentMonth(t.data)).forEach((t) => { totals[t.categoria] = (totals[t.categoria] || 0) + t.valor; });
    return totals;
  }, [transacoes]);
  const chaves = categorias.map((c) => c.key);
  const somaTetos = categorias.reduce((s, c) => s + (c.limiteMensal || 0), 0);
  const gastoMes = chaves.reduce((s, k) => s + (gastoPorCategoria[k] || 0), 0);
  const usado = somaTetos > 0 ? (gastoMes / somaTetos) * 100 : 0;
  const estouradas = categorias.filter((c) => c.limiteMensal > 0 && (gastoPorCategoria[c.key] || 0) > c.limiteMensal).length;
  const historico = useMemo(() => {
    const meses = ultimosMeses(6);
    const somas = somarPorMes(transacoes.filter((t) => t.tipo === "expense" && chaves.includes(t.categoria)), meses, (t) => t.data, (t) => t.valor);
    return meses.map((m, i) => ({ rotulo: m.rotulo, titulo: m.titulo, valores: [somas[i]] }));
  }, [transacoes, categorias]);
  const corAnel = usado >= 100 ? COR_SAIDA : usado >= 80 ? "#E0A75E" : COR_OURO;
  return (
    <div className="flex flex-col gap-5">
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Painel titulo="Orçamento do mês" subtitulo={"Soma de todas as categorias — " + monthLabel()}>
          <ResumoAnel pct={usado} cor={corAnel} centro={somaTetos > 0 ? formatPct(usado) : "—"} sub={somaTetos > 0 ? "do teto usado" : "sem tetos definidos"}
            linhas={[
              { nome: "Gasto no mês", valor: formatMoney(gastoMes), cor: corAnel },
              { nome: "Soma dos tetos", valor: formatMoney(somaTetos) },
              { nome: gastoMes > somaTetos ? "Passou do teto em" : "Ainda dá para gastar", valor: formatMoney(Math.abs(somaTetos - gastoMes)), destaque: gastoMes > somaTetos ? COR_SAIDA : undefined },
              { nome: "Categorias estouradas", valor: estouradas + " de " + categorias.length, destaque: estouradas > 0 ? COR_SAIDA : undefined },
            ]} />
        </Painel>
        <Painel titulo="Gastos mês a mês" subtitulo="Total das saídas nos últimos 6 meses, com a linha da soma dos tetos">
          <GraficoColunas grupos={historico} series={[{ nome: "Gasto", cor: COR_OURO }]} referencia={somaTetos > 0 ? { valor: somaTetos, nome: "Teto" } : null}
            titulo="Gastos dos últimos 6 meses comparados à soma dos tetos" vazio="Nenhuma saída nos últimos 6 meses." />
        </Painel>
      </div>
      <div className="text-sm text-[#F1E9D8]/45">Tetos de gastos mensais por categoria — {monthLabel()}</div>
      <div className="rounded-2xl border border-[#1E3D36] bg-[#12241F] divide-y divide-[#1E3D36]/60">
        {categorias.map((c) => <CategoriaRow key={c.key} categoria={c} gasto={gastoPorCategoria[c.key] || 0} onSave={onUpdateLimite} />)}
      </div>
    </div>
  );
}
