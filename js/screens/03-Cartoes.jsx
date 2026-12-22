/* ================= Tela 3: Cartões de crédito ================= */
function CardModal({ initial, onClose, onSave }) {
  const [nome, setNome] = useState(initial?.nome || "");
  const [limiteTotal, setLimiteTotal] = useState(initial ? valorParaCampo(initial.limiteTotal) : "");
  const [limiteUsado, setLimiteUsado] = useState(initial ? valorParaCampo(initial.limiteUsado) : "0,00");
  const [fechamento, setFechamento] = useState(initial ? String(initial.fechamento) : "5");
  const [vencimento, setVencimento] = useState(initial ? String(initial.vencimento) : "15");
  const [error, setError] = useState("");
  const [enviando, enviar] = useEnvio();
  const submit = () => {
    const lt = parseValor(limiteTotal);
    const lu = parseValor(limiteUsado) || 0;
    if (!nome.trim()) { setError("Informe o nome do cartão."); return; }
    if (!(lt > 0)) { setError("Informe um limite total válido."); return; }
    if (lu < 0 || lu > lt) { setError("O limite utilizado precisa ficar entre zero e o limite total."); return; }
    const f = Number(fechamento), v = Number(vencimento);
    if (!Number.isInteger(f) || !Number.isInteger(v) || f < 1 || f > 31 || v < 1 || v > 31) { setError("Os dias de fechamento e vencimento vão de 1 a 31."); return; }
    enviar(() => onSave({ id: initial?.id, nome: nome.trim(), limiteTotal: lt, limiteUsado: lu, fechamento: Number(fechamento) || 1, vencimento: Number(vencimento) || 1 }));
  };
  return (
    <ModalShell title={initial ? "Editar cartão" : "Novo cartão"} onClose={onClose}>
      <Field label="Nome do cartão"><input autoFocus value={nome} onChange={(e) => setNome(e.target.value)} placeholder="Ex: Nubank Ultravioleta" className={INPUT_CLS} /></Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Limite total"><CampoValor valor={limiteTotal} onChange={setLimiteTotal} placeholder="0,00" className={INPUT_CLS + " tabular-nums"} /></Field>
        <Field label="Limite utilizado"><CampoValor valor={limiteUsado} onChange={setLimiteUsado} className={INPUT_CLS + " tabular-nums"} /></Field>
      </div>
      {initial?.sincronizada && <div className="text-xs text-[#F1E9D8]/60 -mt-2 mb-4">Este cartão vem do banco: o limite total e o utilizado são atualizados a cada sincronização. Nome, fechamento e vencimento ficam como você deixar.</div>}
      <div className="grid grid-cols-2 gap-3">
        <Field label="Dia de fechamento"><input type="number" min="1" max="31" value={fechamento} onChange={(e) => setFechamento(e.target.value)} className={INPUT_CLS} /></Field>
        <Field label="Dia de vencimento"><input type="number" min="1" max="31" value={vencimento} onChange={(e) => setVencimento(e.target.value)} className={INPUT_CLS} /></Field>
      </div>
      {error && <div className="text-xs text-[#E0847F] mb-3">{error}</div>}
      <BotoesModal onClose={onClose} onSalvar={submit} enviando={enviando} />
    </ModalShell>
  );
}
function CartoesScreen({ cartoes, transacoes, onSaveCartao, onDeleteCartao }) {
  const [modal, setModal] = useState(null);
  // até 3 cartões com cor própria; os demais somam em "Outros cartões"
  const seriesCartoes = useMemo(() => {
    const lista = cartoes.length <= 4 ? cartoes : cartoes.slice(0, 3);
    const s = lista.map((c, i) => ({ nome: c.nome, cor: CORES_SERIE[i], ids: [c.id] }));
    if (cartoes.length > 4) s.push({ nome: "Outros cartões", cor: COR_NEUTRA, ids: cartoes.slice(3).map((c) => c.id) });
    return s;
  }, [cartoes]);
  const gastosCartao = useMemo(() => {
    const meses = ultimosMeses(6);
    const porSerie = seriesCartoes.map((s) => somarPorMes(transacoes.filter((t) => t.tipo === "expense" && t.origemTipo === "cartao" && s.ids.includes(t.origemId)), meses, (t) => t.data, (t) => t.valor));
    return meses.map((m, i) => ({ rotulo: m.rotulo, titulo: m.titulo, valores: porSerie.map((v) => v[i]) }));
  }, [transacoes, seriesCartoes]);
  const limiteTotal = cartoes.reduce((s, c) => s + c.limiteTotal, 0);
  const limiteUsado = cartoes.reduce((s, c) => s + c.limiteUsado, 0);
  const segmentosLimite = [
    ...seriesCartoes.map((s) => ({ rotulo: s.nome, cor: s.cor, valor: cartoes.filter((c) => s.ids.includes(c.id)).reduce((t, c) => t + c.limiteUsado, 0) })),
    { rotulo: "Disponível", cor: "#35524B", valor: Math.max(0, limiteTotal - limiteUsado) },
  ];
  return (
    <div className="flex flex-col gap-5">
      <div className="flex justify-end">
        <button onClick={() => setModal("new")} className="inline-flex items-center gap-2 rounded-xl bg-[#D4AF6A] text-[#0D1917] font-semibold text-sm px-4 py-2.5 hover:brightness-110 transition">
          <Icon name="plus" className="w-4 h-4" strokeWidth={2.2} /> Novo cartão
        </button>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Painel titulo="Limite comprometido" subtitulo={cartoes.length ? formatMoney(limiteUsado) + " usados de " + formatMoney(limiteTotal) + " (" + formatPct(limiteTotal > 0 ? (limiteUsado / limiteTotal) * 100 : 0) + ")" : "Soma dos limites dos cartões"}>
          <BarraSegmentada segmentos={segmentosLimite} titulo="Limite comprometido por cartão" vazio="Cadastre um cartão para ver o gráfico." />
        </Painel>
        <Painel titulo="Gastos no cartão" subtitulo="Saídas lançadas em cada cartão, últimos 6 meses">
          <GraficoColunas grupos={gastosCartao} series={seriesCartoes} titulo="Gastos por cartão nos últimos 6 meses" vazio="Nenhum gasto no cartão nos últimos 6 meses." />
        </Painel>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {cartoes.map((c) => {
          const disponivel = c.limiteTotal - c.limiteUsado;
          const pct = c.limiteTotal > 0 ? (c.limiteUsado / c.limiteTotal) * 100 : 0;
          const barColor = pct >= 90 ? "#E0847F" : pct >= 70 ? "#E0A75E" : "#D4AF6A";
          return (
            <div key={c.id} className="rounded-2xl border border-[#1E3D36] bg-gradient-to-br from-[#17302B] to-[#0F1E1C] p-5">
              <div className="flex items-center justify-between mb-4">
                <div className="flex items-center gap-2 text-sm font-medium"><Icon name="card" className="w-4 h-4" />{c.nome}{c.sincronizada && <SeloBanco titulo="Limite usado atualizado pela sincronização com o banco" />}</div>
                <div className="flex items-center gap-1">
                  <button onClick={() => setModal(c)} aria-label="Editar cartão" className="text-[#F1E9D8]/60 hover:text-[#D4AF6A] transition p-1"><Icon name="pencil" className="w-4 h-4" /></button>
                  <DeleteButton onConfirm={() => onDeleteCartao(c.id)} />
                </div>
              </div>
              <div className="grid grid-cols-3 gap-3 mb-4 text-sm">
                <div><div className="text-xs text-[#F1E9D8]/60">Limite total</div><div className="font-semibold tabular-nums">{formatMoney(c.limiteTotal)}</div></div>
                <div><div className="text-xs text-[#F1E9D8]/60">Utilizado</div><div className="font-semibold tabular-nums" style={{ color: "#E0847F" }}>{formatMoney(c.limiteUsado)}</div></div>
                <div><div className="text-xs text-[#F1E9D8]/60">Disponível</div><div className="font-semibold tabular-nums" style={{ color: disponivel >= 0 ? "#7FBFA0" : "#E0847F" }}>{formatMoney(disponivel)}</div></div>
              </div>
              <ProgressBar pct={pct} color={barColor} />
              <div className="mt-2 flex items-center justify-between text-xs text-[#F1E9D8]/60">
                <span>Fecha dia {c.fechamento} · Vence dia {c.vencimento}</span>
                <span className="tabular-nums">{Math.round(pct)}% usado</span>
              </div>
            </div>
          );
        })}
        {cartoes.length === 0 && <div className="text-sm text-[#F1E9D8]/60">Nenhum cartão cadastrado.</div>}
      </div>
      {modal && <CardModal initial={modal === "new" ? null : modal} onClose={() => setModal(null)} onSave={async (d) => { if (await onSaveCartao(d)) setModal(null); }} />}
    </div>
  );
}
