/* ================= App ================= */
function App() {
  const [contas, setContas] = useState(() => (SAVED && SAVED.contas) || INITIAL_CONTAS);
  const [cartoes, setCartoes] = useState(() => {
    const base = (SAVED && SAVED.cartoes) || INITIAL_CARTOES;
    return base.map((c) => ({ fechamento: 10, vencimento: 20, ...c }));
  });
  const [categorias, setCategorias] = useState(() => (SAVED && SAVED.categorias) || INITIAL_CATEGORIAS);
  const [transacoes, setTransacoes] = useState(() => (SAVED && SAVED.transacoes) || INITIAL_TRANSACOES);
  const [metas, setMetas] = useState(() => (SAVED && SAVED.metas) || INITIAL_METAS);
  const [comprasPlanejadas, setComprasPlanejadas] = useState(() => (SAVED && SAVED.comprasPlanejadas) || INITIAL_COMPRAS_PLANEJADAS);
  const [comprasRapidas, setComprasRapidas] = useState(() => (SAVED && SAVED.comprasRapidas) || INITIAL_COMPRAS_RAPIDAS);
  const [activeTab, setActiveTab] = useState("overview");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [toast, setToast] = useState("");
  const nextId = useRef(1000);

  useEffect(() => { if (!toast) return; const t = setTimeout(() => setToast(""), 2600); return () => clearTimeout(t); }, [toast]);
  useEffect(() => {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify({ contas, cartoes, categorias, transacoes, metas, comprasPlanejadas, comprasRapidas })); } catch (e) {}
  }, [contas, cartoes, categorias, transacoes, metas, comprasPlanejadas, comprasRapidas]);

  const handleSaveConta = (data) => { if (data.id) setContas((prev) => prev.map((c) => (c.id === data.id ? { ...c, ...data } : c))); else setContas((prev) => [...prev, { ...data, id: nextId.current++ }]); };
  const handleDeleteConta = (id) => setContas((prev) => prev.filter((c) => c.id !== id));
  const handleSaveCartao = (data) => { if (data.id) setCartoes((prev) => prev.map((c) => (c.id === data.id ? { ...c, ...data } : c))); else setCartoes((prev) => [...prev, { ...data, id: nextId.current++ }]); };
  const handleDeleteCartao = (id) => setCartoes((prev) => prev.filter((c) => c.id !== id));
  const handleUpdateCategoriaLimite = (key, limite) => setCategorias((prev) => prev.map((c) => (c.key === key ? { ...c, limiteMensal: limite } : c)));
  const handleAddTransacao = (data) => { const tx = { ...data, id: nextId.current++ }; setTransacoes((prev) => [...prev, tx]); adjustBalances(tx, 1, setContas, setCartoes); setToast("Transação adicionada."); };
  const handleUpdateTransacao = (oldTx, data) => {
    const newTx = { ...oldTx, ...data };
    adjustBalances(oldTx, -1, setContas, setCartoes);
    adjustBalances(newTx, 1, setContas, setCartoes);
    setTransacoes((prev) => prev.map((t) => (t.id === oldTx.id ? newTx : t)));
    setToast("Transação atualizada.");
  };
  const handleDeleteTransacao = (tx) => { adjustBalances(tx, -1, setContas, setCartoes); setTransacoes((prev) => prev.filter((t) => t.id !== tx.id)); };
  const handleSaveMeta = (data) => { if (data.id) setMetas((prev) => prev.map((m) => (m.id === data.id ? { ...m, ...data } : m))); else setMetas((prev) => [...prev, { ...data, id: nextId.current++ }]); };
  const handleDeleteMeta = (id) => setMetas((prev) => prev.filter((m) => m.id !== id));
  const handleDeposit = (goalId, amount, origemValue) => {
    const contaId = Number(origemValue.split(":")[1]);
    setMetas((prev) => prev.map((g) => {
      if (g.id !== goalId) return g;
      const applied = Math.min(amount, Math.max(0, g.valorAlvo - g.valorAtual));
      if (applied > 0) setContas((cs) => cs.map((c) => (c.id === contaId ? { ...c, saldo: c.saldo - applied } : c)));
      return { ...g, valorAtual: g.valorAtual + applied, aportes: [...g.aportes, { data: todayISO(), valor: applied }] };
    }));
    setToast("Aporte adicionado à meta.");
  };
  const handleSavePlanned = (data) => { if (data.id) setComprasPlanejadas((prev) => prev.map((i) => (i.id === data.id ? { ...i, ...data } : i))); else setComprasPlanejadas((prev) => [...prev, { ...data, id: nextId.current++ }]); };
  const handleDeletePlanned = (id) => setComprasPlanejadas((prev) => prev.filter((i) => i.id !== id));
  const handleTogglePlanned = (id) => setComprasPlanejadas((prev) => prev.map((i) => (i.id === id ? { ...i, comprado: !i.comprado } : i)));
  const handleAddQuick = (item) => setComprasRapidas((prev) => [...prev, { id: nextId.current++, marcado: false, valorReal: null, ...item }]);
  const handleUpdateQuickValor = (id, v) => setComprasRapidas((prev) => prev.map((i) => (i.id === id ? { ...i, valorReal: v } : i)));
  const handleToggleQuick = (id) => setComprasRapidas((prev) => prev.map((i) => (i.id === id ? { ...i, marcado: !i.marcado } : i)));
  const handleRemoveQuick = (id) => setComprasRapidas((prev) => prev.filter((i) => i.id !== id));
  const handleFinalizeQuick = ({ origemValue, categoria, titulo }) => {
    const checked = comprasRapidas.filter((i) => i.marcado);
    const total = checked.reduce((s, i) => s + (Number(i.valorReal) || 0), 0);
    if (!(total > 0)) { setToast("Nenhum valor informado."); return; }
    const parts = origemValue.split(":");
    const tx = { id: nextId.current++, titulo, data: todayISO(), categoria, tipo: "expense", valor: total, origemTipo: parts[0], origemId: Number(parts[1]) };
    setTransacoes((prev) => [...prev, tx]);
    adjustBalances(tx, 1, setContas, setCartoes);
    setComprasRapidas((prev) => prev.filter((i) => !i.marcado));
    setToast("Lista finalizada — transação lançada no extrato.");
  };

  const handleExportJson = async () => {
    const data = { contas, cartoes, categorias, transacoes, metas, comprasPlanejadas, comprasRapidas };
    const ok = await saveFile("meu-dinheiro-dados.json", JSON.stringify(data, null, 2), "application/json");
    setToast(ok ? "Dados exportados (.json)." : "Não foi possível exportar.");
  };
  const handleExportSql = async () => {
    const data = { contas, cartoes, categorias, transacoes, metas, comprasPlanejadas, comprasRapidas };
    const ok = await saveFile("meu-dinheiro-backup-sql.txt", buildSqlDump(data), "text/plain");
    setToast(ok ? "Script SQL exportado (.txt)." : "Não foi possível exportar.");
  };
  const handleImportFile = (e) => {
    const file = e.target.files && e.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      try {
        const data = JSON.parse(reader.result);
        if (data.contas) setContas(data.contas);
        if (data.cartoes) setCartoes(data.cartoes);
        if (data.categorias) setCategorias(data.categorias);
        if (data.transacoes) setTransacoes(data.transacoes);
        if (data.metas) setMetas(data.metas);
        if (data.comprasPlanejadas) setComprasPlanejadas(data.comprasPlanejadas);
        if (data.comprasRapidas) setComprasRapidas(data.comprasRapidas);
        setToast("Dados importados.");
      } catch (err) { setToast("Arquivo inválido."); }
    };
    reader.readAsText(file);
    e.target.value = "";
  };

  const currentTab = TABS.find((t) => t.key === activeTab);

  return (
    <div className="min-h-screen flex">
      <Sidebar active={activeTab} onSelect={setActiveTab} open={sidebarOpen} onClose={() => setSidebarOpen(false)} />
      <div className="flex-1 min-w-0 px-4 sm:px-6 lg:px-8 py-6">
        <TopBar title={currentTab.label} onMenuClick={() => setSidebarOpen(true)} onExportJson={handleExportJson} onExportSql={handleExportSql} onImportFile={handleImportFile} />
        {activeTab === "overview" && <OverviewScreen contas={contas} cartoes={cartoes} categorias={categorias} transacoes={transacoes} metas={metas} onAddTransacao={handleAddTransacao} setActiveTab={setActiveTab} />}
        {activeTab === "contas" && <ContasScreen contas={contas} onSaveConta={handleSaveConta} onDeleteConta={handleDeleteConta} />}
        {activeTab === "cartoes" && <CartoesScreen cartoes={cartoes} onSaveCartao={handleSaveCartao} onDeleteCartao={handleDeleteCartao} />}
        {activeTab === "transacoes" && <TransacoesScreen contas={contas} cartoes={cartoes} categorias={categorias} transacoes={transacoes} onAddTransacao={handleAddTransacao} onUpdateTransacao={handleUpdateTransacao} onDeleteTransacao={handleDeleteTransacao} />}
        {activeTab === "orcamento" && <OrcamentoScreen categorias={categorias} transacoes={transacoes} onUpdateLimite={handleUpdateCategoriaLimite} />}
        {activeTab === "metas" && <MetasScreen metas={metas} contas={contas} categorias={categorias} onSaveMeta={handleSaveMeta} onDeleteMeta={handleDeleteMeta} onDeposit={handleDeposit} />}
        {activeTab === "comprasPlanejadas" && <ComprasPlanejadasScreen comprasPlanejadas={comprasPlanejadas} categorias={categorias} onSaveItem={handleSavePlanned} onDeleteItem={handleDeletePlanned} onToggleComprado={handleTogglePlanned} />}
        {activeTab === "comprasRapidas" && <ComprasRapidasScreen comprasRapidas={comprasRapidas} contas={contas} cartoes={cartoes} categorias={categorias} onAddQuick={handleAddQuick} onUpdateQuickValor={handleUpdateQuickValor} onToggleQuick={handleToggleQuick} onRemoveQuick={handleRemoveQuick} onFinalize={handleFinalizeQuick} />}
      </div>
      <Toast message={toast} />
    </div>
  );
}

ReactDOM.createRoot(document.getElementById("root")).render(<App />);
