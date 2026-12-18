/* ================= Tela 1: Visão geral ================= */
function StatCard({ label, value, icon, color, valueColor }) {
  color = color || "#D4AF6A";
  return (
    <div className="rounded-2xl border border-[#1E3D36] bg-[#12241F] p-5 flex items-center gap-3">
      <div className="w-10 h-10 rounded-full flex items-center justify-center shrink-0" style={{ background: color + "22", color }}><Icon name={icon} className="w-5 h-5" /></div>
      <div className="min-w-0"><div className="text-xs text-[#F1E9D8]/50 truncate">{label}</div><div className="text-lg font-semibold tabular-nums" style={valueColor ? { color: valueColor } : undefined}>{value}</div></div>
    </div>
  );
}
function ShortcutBtn({ label, icon, onClick }) {
  return (
    <button onClick={onClick} className="inline-flex items-center gap-2 rounded-xl border border-[#1E3D36] px-3.5 py-2 text-sm text-[#F1E9D8]/80 hover:border-[#D4AF6A]/50 hover:text-[#D4AF6A] transition">
      <Icon name={icon} className="w-4 h-4" /> {label}
    </button>
  );
}
function OverviewScreen({ contas, cartoes, categorias, transacoes, metas, onAddTransacao, setActiveTab }) {
  const [modal, setModal] = useState(false);
  const saldoGeral = contas.reduce((s, c) => s + c.saldo, 0);
  const faturaCartoes = cartoes.reduce((s, c) => s + c.limiteUsado, 0);
  const entradasMes = useMemo(() => transacoes.filter((t) => t.tipo === "income" && isCurrentMonth(t.data)).reduce((s, t) => s + t.valor, 0), [transacoes]);
  const saidasMes = useMemo(() => transacoes.filter((t) => t.tipo === "expense" && isCurrentMonth(t.data)).reduce((s, t) => s + t.valor, 0), [transacoes]);
  const metasAtivas = metas.filter((m) => m.valorAtual < m.valorAlvo).length;
  return (
    <div className="flex flex-col gap-5">
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <StatCard label="Saldo geral consolidado" value={formatMoney(saldoGeral)} icon="wallet" color={saldoGeral < 0 ? "#E0847F" : undefined} valueColor={saldoGeral < 0 ? "#E0847F" : undefined} />
        <StatCard label="Fatura atual dos cartões" value={formatMoney(faturaCartoes)} icon="card" color="#E0847F" />
        <StatCard label={"Entradas — " + monthLabel()} value={formatMoney(entradasMes)} icon="up" color="#7FBFA0" />
        <StatCard label={"Saídas — " + monthLabel()} value={formatMoney(saidasMes)} icon="down" color="#E0847F" />
      </div>
      <div className="rounded-2xl border border-[#1E3D36] bg-[#12241F] p-6">
        <div className="text-sm font-semibold mb-3">Atalhos rápidos</div>
        <div className="flex flex-wrap gap-2">
          <button onClick={() => setModal(true)} className="inline-flex items-center gap-2 rounded-xl bg-[#D4AF6A] text-[#0D1917] font-semibold text-sm px-4 py-2.5 hover:brightness-110 transition">
            <Icon name="plus" className="w-4 h-4" strokeWidth={2.2} /> Nova transação
          </button>
          <ShortcutBtn label="Contas bancárias" icon="bank" onClick={() => setActiveTab("contas")} />
          <ShortcutBtn label="Cartões" icon="card" onClick={() => setActiveTab("cartoes")} />
          <ShortcutBtn label="Orçamento" icon="target" onClick={() => setActiveTab("orcamento")} />
          <ShortcutBtn label={"Metas (" + metasAtivas + " em andamento)"} icon="flag" onClick={() => setActiveTab("metas")} />
          <ShortcutBtn label="Lista rápida" icon="check" onClick={() => setActiveTab("comprasRapidas")} />
        </div>
      </div>
      {modal && <TransactionModal contas={contas} cartoes={cartoes} categorias={categorias} onClose={() => setModal(false)} onSave={async (d) => { if (await onAddTransacao(d)) setModal(false); }} />}
    </div>
  );
}
