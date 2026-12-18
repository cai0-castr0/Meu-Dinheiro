/* ================= navegação ================= */
const TABS = [
  { key: "overview", label: "Visão geral", icon: "home" },
  { key: "contas", label: "Contas bancárias", icon: "bank" },
  { key: "cartoes", label: "Cartões de crédito", icon: "card" },
  { key: "transacoes", label: "Transações", icon: "list" },
  { key: "orcamento", label: "Orçamento", icon: "target" },
  { key: "metas", label: "Metas financeiras", icon: "flag" },
  { key: "comprasPlanejadas", label: "Compras planejadas", icon: "shoppingBag" },
  { key: "comprasRapidas", label: "Lista rápida", icon: "check" },
];
function Sidebar({ active, onSelect, open, onClose }) {
  return (
    <>
      {open && <div className="fixed inset-0 bg-black/60 z-40 md:hidden" onClick={onClose} />}
      <div className={"fixed md:static inset-y-0 left-0 z-50 w-64 shrink-0 h-screen md:h-auto bg-[#12241F] border-r border-[#1E3D36] flex flex-col p-4 transition-transform " +
        (open ? "translate-x-0" : "-translate-x-full") + " md:translate-x-0"}>
        <div className="flex items-center gap-2.5 px-2 mb-6">
          <div className="w-9 h-9 rounded-full bg-[#D4AF6A] text-[#0D1917] flex items-center justify-center shrink-0"><Icon name="wallet" className="w-4 h-4" strokeWidth={2} /></div>
          <div className="font-semibold">Meu Dinheiro</div>
        </div>
        <nav className="flex flex-col gap-1 overflow-y-auto">
          {TABS.map((t) => (
            <button key={t.key} onClick={() => { onSelect(t.key); onClose(); }}
                    className={"flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm transition text-left " +
                      (active === t.key ? "bg-[#D4AF6A]/12 text-[#D4AF6A] font-medium" : "text-[#F1E9D8]/65 hover:bg-white/[0.03]")}>
              <Icon name={t.icon} className="w-4 h-4 shrink-0" />
              {t.label}
            </button>
          ))}
        </nav>
      </div>
    </>
  );
}
function TopBar({ title, onMenuClick, onExportJson, onExportSql, onImportFile }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 mb-5">
      <div className="flex items-center gap-3">
        <button onClick={onMenuClick} className="md:hidden text-[#F1E9D8]/70 p-1" aria-label="Abrir menu"><Icon name="list" className="w-5 h-5" /></button>
        <div className="text-lg font-semibold">{title}</div>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <button onClick={onExportJson} className="inline-flex items-center gap-1.5 text-xs font-medium rounded-lg border border-[#1E3D36] px-3 py-2 text-[#F1E9D8]/70 hover:border-[#F1E9D8]/30 transition">
          <Icon name="download" className="w-3.5 h-3.5" /> Exportar .json
        </button>
        <button onClick={onExportSql} className="inline-flex items-center gap-1.5 text-xs font-medium rounded-lg border border-[#1E3D36] px-3 py-2 text-[#F1E9D8]/70 hover:border-[#F1E9D8]/30 transition">
          <Icon name="download" className="w-3.5 h-3.5" /> Exportar .sql
        </button>
        <label className="inline-flex items-center gap-1.5 text-xs font-medium rounded-lg border border-[#1E3D36] px-3 py-2 text-[#F1E9D8]/70 hover:border-[#F1E9D8]/30 transition cursor-pointer">
          <Icon name="upload" className="w-3.5 h-3.5" /> Importar dados
          <input type="file" accept="application/json,.json" onChange={onImportFile} className="hidden" />
        </label>
      </div>
    </div>
  );
}
