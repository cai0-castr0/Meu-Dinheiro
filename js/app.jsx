/* ================= App =================
   O estado vem do servidor (GET /api/estado). Cada ação chama a API, que grava
   no SQLite, e em seguida o painel recarrega o estado atualizado do banco. */
const ESTADO_VAZIO = { contas: [], cartoes: [], categorias: [], transacoes: [], metas: [], comprasPlanejadas: [], comprasRapidas: [] };

function App() {
  const [dados, setDados] = useState(ESTADO_VAZIO);
  const [carregando, setCarregando] = useState(true);
  const [erroConexao, setErroConexao] = useState("");
  const [activeTab, setActiveTab] = useState("overview");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [toast, setToast] = useState("");
  const timersValor = useRef({});
  const { contas, cartoes, categorias, transacoes, metas, comprasPlanejadas, comprasRapidas } = dados;

  const recarregar = async () => { const e = await api.estado(); setDados(e); return e; };

  useEffect(() => {
    (async () => {
      try {
        const e = await recarregar();
        if (await migrarLocalStorageSePreciso(e)) { await recarregar(); setToast("Dados antigos do navegador migrados para o banco."); }
        setErroConexao("");
      } catch (err) { setErroConexao(err.message); }
      setCarregando(false);
    })();
  }, []);
  useEffect(() => { if (!toast) return; const t = setTimeout(() => setToast(""), 2600); return () => clearTimeout(t); }, [toast]);

  /* Executa uma gravação na API, recarrega o banco e mostra a mensagem (ou o erro). */
  const executar = async (acao, mensagemOk) => {
    try {
      await acao();
      await recarregar();
      if (mensagemOk) setToast(mensagemOk);
    } catch (err) { setToast(err.message); }
  };

  const handleSaveConta = (data) => executar(() => api.salvarConta(data), "Conta salva.");
  const handleDeleteConta = (id) => executar(() => api.apagarConta(id), "Conta removida.");
  const handleSaveCartao = (data) => executar(() => api.salvarCartao(data), "Cartão salvo.");
  const handleDeleteCartao = (id) => executar(() => api.apagarCartao(id), "Cartão removido.");
  const handleUpdateCategoriaLimite = (key, limite) => executar(() => api.atualizarLimite(key, limite), "Limite atualizado.");
  const handleAddTransacao = (data) => executar(() => api.criarTransacao(data), "Transação adicionada.");
  const handleUpdateTransacao = (oldTx, data) => executar(() => api.atualizarTransacao(oldTx.id, { ...oldTx, ...data }), "Transação atualizada.");
  const handleDeleteTransacao = (tx) => executar(() => api.apagarTransacao(tx.id), "Transação removida.");
  const handleSaveMeta = (data) => executar(() => api.salvarMeta(data), "Meta salva.");
  const handleDeleteMeta = (id) => executar(() => api.apagarMeta(id), "Meta removida.");
  const handleDeposit = (goalId, amount, origemValue) =>
    executar(() => api.aportarMeta(goalId, amount, Number(origemValue.split(":")[1])), "Aporte adicionado à meta.");
  const handleSavePlanned = (data) => executar(() => api.salvarPlanejada(data), "Compra planejada salva.");
  const handleDeletePlanned = (id) => executar(() => api.apagarPlanejada(id));
  const handleTogglePlanned = (id) => executar(() => api.alternarPlanejada(id));
  const handleAddQuick = (item) => executar(() => api.criarRapida(item));
  const handleToggleQuick = (id) => {
    const item = comprasRapidas.find((i) => i.id === id);
    if (item) executar(() => api.atualizarRapida(id, { marcado: !item.marcado }));
  };
  const handleRemoveQuick = (id) => executar(() => api.apagarRapida(id));
  /* O valor muda a cada tecla: atualiza a tela na hora e só grava no banco
     quando a pessoa para de digitar (400 ms), para não travar o campo. */
  const handleUpdateQuickValor = (id, v) => {
    setDados((prev) => ({ ...prev, comprasRapidas: prev.comprasRapidas.map((i) => (i.id === id ? { ...i, valorReal: v } : i)) }));
    clearTimeout(timersValor.current[id]);
    timersValor.current[id] = setTimeout(() => {
      delete timersValor.current[id];
      api.atualizarRapida(id, { valorReal: v }).catch((err) => setToast(err.message));
    }, 400);
  };
  const handleFinalizeQuick = ({ origemValue, categoria, titulo }) => {
    const parts = origemValue.split(":");
    executar(async () => {
      // garante que os valores ainda em espera foram gravados antes de somar
      await Promise.all(comprasRapidas.filter((i) => timersValor.current[i.id]).map((i) => {
        clearTimeout(timersValor.current[i.id]); delete timersValor.current[i.id];
        return api.atualizarRapida(i.id, { valorReal: i.valorReal });
      }));
      await api.finalizarRapidas({ origemTipo: parts[0], origemId: Number(parts[1]), categoria, titulo });
    }, "Lista finalizada — transação lançada no extrato.");
  };

  const currentTab = TABS.find((t) => t.key === activeTab);

  if (carregando) return <div className="min-h-screen flex items-center justify-center text-[#F1E9D8]/60">Carregando dados do banco…</div>;
  if (erroConexao) return (
    <div className="min-h-screen flex items-center justify-center px-6">
      <div className="max-w-md text-center space-y-3">
        <div className="text-lg font-semibold">Não foi possível falar com o servidor</div>
        <div className="text-sm text-[#F1E9D8]/60">{erroConexao}</div>
        <div className="text-sm text-[#F1E9D8]/60">Na pasta do projeto, rode <code>py servidor.py</code> e abra http://localhost:8000.</div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex">
      <Sidebar active={activeTab} onSelect={setActiveTab} open={sidebarOpen} onClose={() => setSidebarOpen(false)} />
      <div className="flex-1 min-w-0 px-4 sm:px-6 lg:px-8 py-6">
        <TopBar title={currentTab.label} onMenuClick={() => setSidebarOpen(true)} />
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
