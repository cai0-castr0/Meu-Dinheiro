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
  /* Fundo dourado que desliza até a aba ativa em vez de pular de uma para outra. */
  const navRef = useRef(null);
  const [marcador, setMarcador] = useState(null);
  React.useLayoutEffect(() => {
    const botao = navRef.current && navRef.current.querySelector('[data-ativo="true"]');
    if (botao) setMarcador({ top: botao.offsetTop, height: botao.offsetHeight });
  }, [active]);
  return (
    <>
      {open && <div className="fixed inset-0 bg-black/60 z-40 md:hidden" style={{ animation: "fundoIn .25s ease" }} onClick={onClose} />}
      <div className={"fixed md:static inset-y-0 left-0 z-50 w-64 shrink-0 h-screen md:h-auto bg-[#12241F] border-r border-[#1E3D36] flex flex-col p-4 transition-transform duration-300 ease-out " +
        (open ? "translate-x-0" : "-translate-x-full") + " md:translate-x-0"}>
        {/* a carteira (e o nome) levam de volta à Visão geral */}
        <button onClick={() => { onSelect("overview"); onClose(); }} title="Ir para a Visão geral" aria-label="Meu Dinheiro, ir para a Visão geral"
                className="group flex items-center gap-2.5 px-2 mb-6 text-left rounded-xl">
          <div className="w-9 h-9 rounded-full bg-[#D4AF6A] text-[#0D1917] flex items-center justify-center shrink-0 transition group-hover:brightness-110 group-hover:scale-105"><Icon name="wallet" className="w-4 h-4" strokeWidth={2} /></div>
          <div className="font-semibold">Meu Dinheiro</div>
        </button>
        <nav ref={navRef} className="relative flex flex-col gap-1 overflow-y-auto">
          {marcador && <div aria-hidden="true" className="absolute inset-x-0 rounded-xl bg-[#D4AF6A]/12 pointer-events-none marcador-aba" style={{ top: marcador.top, height: marcador.height }} />}
          {TABS.map((t) => (
            <button key={t.key} data-ativo={active === t.key} aria-current={active === t.key ? "page" : undefined} onClick={() => { onSelect(t.key); onClose(); }}
                    className={"relative flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm transition-colors duration-300 text-left " +
                      (active === t.key ? "text-[#D4AF6A] font-medium" : "text-[#F1E9D8]/65 hover:bg-white/[0.03]")}>
              <Icon name={t.icon} className="w-4 h-4 shrink-0" />
              {t.label}
            </button>
          ))}
        </nav>
      </div>
    </>
  );
}
/* acao (opcional): botão pequeno no canto superior direito, ex.: "Nova transação" na Visão geral. */
function TopBar({ title, onMenuClick, acao }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 mb-5">
      <div className="flex items-center gap-3">
        <button onClick={onMenuClick} className="md:hidden text-[#F1E9D8]/70 p-1" aria-label="Abrir menu"><Icon name="list" className="w-5 h-5" /></button>
        <div key={title} className="text-lg font-semibold titulo-anim">{title}</div>
      </div>
      {acao}
    </div>
  );
}
