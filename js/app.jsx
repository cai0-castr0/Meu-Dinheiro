/* ================= App =================
   O estado vem do servidor (GET /api/estado). Cada ação chama a API, que grava
   no SQLite, e em seguida o painel recarrega o estado atualizado do banco. */
const ESTADO_VAZIO = { contas: [], cartoes: [], categorias: [], transacoes: [], metas: [], comprasPlanejadas: [], comprasRapidas: [] };

function App() {
  const [dados, setDados] = useState(ESTADO_VAZIO);
  const [carregando, setCarregando] = useState(true);
  const [erroConexao, setErroConexao] = useState("");
  const [precisaEntrar, setPrecisaEntrar] = useState(null); // API em MODO=demo pediu login: a mensagem dela
  const [sessao, setSessao] = useState(() => (MODO_DEMO ? null : api.auth.sessao()));
  const [activeTab, setActiveTab] = useState("overview");
  const [filtroTransacoes, setFiltroTransacoes] = useState(null); // filtro com que a tela de Transações abre
  const [novaTransacao, setNovaTransacao] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [toast, setToast] = useState(null); // { texto, erro }
  const timersValor = useRef({});
  const { contas, cartoes, categorias, transacoes, metas, comprasPlanejadas, comprasRapidas } = dados;

  const recarregar = async () => { const e = await api.estado(); setDados(e); return e; };

  const abrir = async () => {
    try {
      const e = await recarregar();
      if (await migrarLocalStorageSePreciso(e)) { await recarregar(); avisar("Dados antigos do navegador migrados para o banco."); }
      setErroConexao("");
      setPrecisaEntrar(null);
    } catch (err) {
      if (err instanceof ErroPrecisaEntrar) { setPrecisaEntrar(sessao ? err.message : ""); setSessao(null); }
      else setErroConexao(err.message);
    }
    setCarregando(false);
  };
  useEffect(() => { abrir(); }, []);
  const aoEntrar = async () => { setSessao(api.auth.sessao()); setActiveTab("overview"); await abrir(); };
  const sair = () => { api.auth.sair(); setSessao(null); setDados(ESTADO_VAZIO); setPrecisaEntrar(""); };
  useEffect(() => { if (!toast) return; const t = setTimeout(() => setToast(null), toast.erro ? 5000 : 2600); return () => clearTimeout(t); }, [toast]);
  const avisar = (texto) => setToast({ texto, erro: false });
  const avisarErro = (texto) => setToast({ texto, erro: true });

  /* Executa uma gravação na API, recarrega o banco e mostra a mensagem (ou o erro).
     Devolve true se deu certo: os formulários só fecham nesse caso, para não perder o que foi digitado.
     mensagemOk pode ser uma função que recebe a resposta da API. */
  const executar = async (acao, mensagemOk) => {
    let resposta;
    try {
      resposta = await acao();
    } catch (err) {
      if (err instanceof ErroPrecisaEntrar) { setSessao(null); setPrecisaEntrar(err.message); return false; }
      avisarErro(err.message);
      try { await recarregar(); } catch (e) { /* mantém o que está na tela */ }
      return false;
    }
    try { await recarregar(); } catch (err) { avisarErro(err.message); return true; }
    const texto = typeof mensagemOk === "function" ? mensagemOk(resposta) : mensagemOk;
    if (texto) avisar(texto);
    return true;
  };

  /* Sincronização com os bancos: pode levar alguns segundos (o servidor busca na Pluggy). */
  const handleSincronizar = () => executar(() => api.sincronizar(), (r) => {
    const base = r.novas === 0 ? "Sincronizado. Nenhuma transação nova." : "Sincronizado. " + r.novas + (r.novas === 1 ? " transação nova." : " transações novas.");
    return r.avisos && r.avisos.length ? base + " " + r.avisos.join(" ") : base;
  });
  const handleSaveConta = (data) => executar(() => api.salvarConta(data), "Conta salva.");
  const handleDeleteConta = (id) => executar(() => api.apagarConta(id), "Conta removida.");
  const handleSaveCartao = (data) => executar(() => api.salvarCartao(data), "Cartão salvo.");
  const handleDeleteCartao = (id) => executar(() => api.apagarCartao(id), "Cartão removido.");
  const handlePagarFatura = (id, data) => executar(() => api.pagarFatura(id, data), "Pagamento registrado: saiu da conta e o limite foi liberado.");
  const handleDesfazerPagamento = (id, pagamentoId) => executar(() => api.desfazerPagamento(id, pagamentoId), "Pagamento desfeito.");
  const handleUpdateCategoriaLimite = (key, limite) => executar(() => api.atualizarLimite(key, limite), "Limite atualizado.");
  const handleAddTransacao = (data) => executar(() => api.criarTransacao(data), "Transação adicionada.");
  const handleUpdateTransacao = (oldTx, data) => executar(() => api.atualizarTransacao(oldTx.id, { ...oldTx, ...data }), "Transação atualizada.");
  const handleDeleteTransacao = (tx) => executar(() => api.apagarTransacao(tx.id), "Transação removida.");
  const handleSaveMeta = (data) => executar(() => api.salvarMeta(data), "Meta salva.");
  const handleDeleteMeta = (id) => executar(() => api.apagarMeta(id),
    (r) => (r && r.devolvido > 0 ? "Meta removida. " + formatMoney(r.devolvido) + " voltaram para as contas." : "Meta removida."));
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
      api.atualizarRapida(id, { valorReal: v }).catch((err) => { avisarErro(err.message); recarregar().catch(() => {}); });
    }, 400);
  };
  const handleFinalizeQuick = ({ origemValue, categoria, titulo }) => {
    const parts = origemValue.split(":");
    return executar(async () => {
      // garante que os valores ainda em espera foram gravados antes de somar
      await Promise.all(comprasRapidas.filter((i) => timersValor.current[i.id]).map((i) => {
        clearTimeout(timersValor.current[i.id]); delete timersValor.current[i.id];
        return api.atualizarRapida(i.id, { valorReal: i.valorReal });
      }));
      await api.finalizarRapidas({ origemTipo: parts[0], origemId: Number(parts[1]), categoria, titulo });
    }, "Lista finalizada — transação lançada no extrato.");
  };

  /* Modo demonstração: volta tudo aos dados fictícios do começo. */
  const handleRestaurarDemo = () => executar(async () => { Demo.restaurar(); }, "Dados de exemplo restaurados.");

  const currentTab = TABS.find((t) => t.key === activeTab);
  /* Troca de tela: volta ao topo e deixa a animação de entrada (css/styles.css) cuidar do resto.
     filtro (opcional) só vale para Transações: { tipo, periodo, categoria, origem }. */
  const trocarTela = (key, filtro) => {
    if (key === activeTab && !filtro && !filtroTransacoes) return;
    setFiltroTransacoes(filtro || null);
    setActiveTab(key);
    window.scrollTo({ top: 0 });
  };
  const botaoNovaTransacao = activeTab === "overview" && (
    <button onClick={() => setNovaTransacao(true)} className="inline-flex items-center gap-1.5 rounded-lg bg-[#D4AF6A] text-[#0D1917] font-semibold text-xs px-3 py-2 hover:brightness-110 transition">
      <Icon name="plus" className="w-3.5 h-3.5" strokeWidth={2.4} /> Nova transação
    </button>
  );

  if (carregando) return <div className="min-h-screen flex items-center justify-center text-[#F1E9D8]/60">Carregando dados do banco…</div>;
  if (precisaEntrar !== null) return <TelaEntrar aviso={precisaEntrar} onEntrou={aoEntrar} />;

  if (erroConexao) return (
    <div className="min-h-screen flex items-center justify-center px-6">
      <div className="max-w-md text-center space-y-3">
        <div className="text-lg font-semibold">{MODO_DEMO ? "Não foi possível abrir a demonstração" : "Não foi possível falar com o servidor"}</div>
        <div className="text-sm text-[#F1E9D8]/60">{erroConexao}</div>
        {!MODO_DEMO && <div className="text-sm text-[#F1E9D8]/60">Na pasta do projeto, rode <code>py servidor.py</code> e abra http://localhost:8080.</div>}
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex">
      <Sidebar active={activeTab} onSelect={trocarTela} open={sidebarOpen} onClose={() => setSidebarOpen(false)} />
      <div className="flex-1 min-w-0 px-4 sm:px-6 lg:px-8 py-6">
        {MODO_DEMO && <FaixaDemo onRestaurar={handleRestaurarDemo} />}
        {!MODO_DEMO && sessao && <FaixaSessao sessao={sessao} onSair={sair} />}
        <TopBar title={currentTab.label} onMenuClick={() => setSidebarOpen(true)} acao={botaoNovaTransacao} />
        <ErrorBoundary chave={activeTab}>
        {/* a chave inclui o filtro: vir de outro atalho com outro filtro recria a tela de Transações */}
        <div key={activeTab + JSON.stringify(filtroTransacoes || {})} className="tela-anim">
        {activeTab === "overview" && <OverviewScreen contas={contas} cartoes={cartoes} categorias={categorias} transacoes={transacoes} navegar={trocarTela} />}
        {activeTab === "contas" && <ContasScreen contas={contas} transacoes={transacoes} categorias={categorias} sincronizacao={dados.sincronizacao} onSincronizar={handleSincronizar} onSaveConta={handleSaveConta} onDeleteConta={handleDeleteConta} navegar={trocarTela} />}
        {activeTab === "cartoes" && <CartoesScreen cartoes={cartoes} contas={contas} transacoes={transacoes} onSaveCartao={handleSaveCartao} onDeleteCartao={handleDeleteCartao} onPagarFatura={handlePagarFatura} onDesfazerPagamento={handleDesfazerPagamento} />}
        {activeTab === "transacoes" && <TransacoesScreen contas={contas} cartoes={cartoes} categorias={categorias} transacoes={transacoes} onAddTransacao={handleAddTransacao} onUpdateTransacao={handleUpdateTransacao} onDeleteTransacao={handleDeleteTransacao} filtroInicial={filtroTransacoes} />}
        {activeTab === "orcamento" && <OrcamentoScreen categorias={categorias} transacoes={transacoes} onUpdateLimite={handleUpdateCategoriaLimite} />}
        {activeTab === "metas" && <MetasScreen metas={metas} contas={contas} categorias={categorias} onSaveMeta={handleSaveMeta} onDeleteMeta={handleDeleteMeta} onDeposit={handleDeposit} />}
        {activeTab === "comprasPlanejadas" && <ComprasPlanejadasScreen comprasPlanejadas={comprasPlanejadas} categorias={categorias} onSaveItem={handleSavePlanned} onDeleteItem={handleDeletePlanned} onToggleComprado={handleTogglePlanned} />}
        {activeTab === "comprasRapidas" && <ComprasRapidasScreen comprasRapidas={comprasRapidas} contas={contas} cartoes={cartoes} categorias={categorias} onAddQuick={handleAddQuick} onUpdateQuickValor={handleUpdateQuickValor} onToggleQuick={handleToggleQuick} onRemoveQuick={handleRemoveQuick} onFinalize={handleFinalizeQuick} />}
        </div>
        </ErrorBoundary>
      </div>
      {novaTransacao && <TransactionModal contas={contas} cartoes={cartoes} categorias={categorias} onClose={() => setNovaTransacao(false)}
        onSave={async (d) => { if (await handleAddTransacao(d)) setNovaTransacao(false); }} />}
      <Toast message={toast} />
    </div>
  );
}

ReactDOM.createRoot(document.getElementById("root")).render(<App />);
