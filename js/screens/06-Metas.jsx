/* ================= Tela 6: Metas financeiras ================= */
function GoalModal({ initial, categorias, onClose, onSave }) {
  const [titulo, setTitulo] = useState(initial?.titulo || "");
  const [valorAlvo, setValorAlvo] = useState(initial ? String(initial.valorAlvo) : "");
  const [valorAtual, setValorAtual] = useState(initial ? String(initial.valorAtual) : "0");
  const [categoria, setCategoria] = useState(initial?.categoria || categorias[0].key);
  const [dataLimite, setDataLimite] = useState(initial?.dataLimite || "");
  const [prioridade, setPrioridade] = useState(initial?.prioridade || "Média");
  const [error, setError] = useState("");
  const [enviando, enviar] = useEnvio();
  const submit = () => {
    const alvo = parseFloat(String(valorAlvo).replace(",", "."));
    const atual = parseFloat(String(valorAtual).replace(",", ".")) || 0;
    if (!titulo.trim()) { setError("Informe um título."); return; }
    if (!(alvo > 0)) { setError("Informe um valor alvo válido."); return; }
    if (atual < 0 || atual > alvo) { setError("O valor guardado precisa ficar entre zero e o valor alvo."); return; }
    enviar(() => onSave({ id: initial?.id, titulo: titulo.trim(), valorAlvo: alvo, valorAtual: atual, categoria, dataLimite, prioridade, aportes: initial?.aportes || [] }));
  };
  return (
    <ModalShell title={initial ? "Editar meta" : "Nova meta"} onClose={onClose}>
      <Field label="Nome da meta"><input autoFocus value={titulo} onChange={(e) => setTitulo(e.target.value)} className={INPUT_CLS} /></Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Valor alvo"><input type="number" step="0.01" value={valorAlvo} onChange={(e) => setValorAlvo(e.target.value)} className={INPUT_CLS + " tabular-nums"} /></Field>
        <Field label={initial ? "Valor guardado" : "Já guardado"}><input type="number" step="0.01" value={valorAtual} disabled={!!initial} title={initial ? "Muda só com aportes" : undefined} onChange={(e) => setValorAtual(e.target.value)} className={INPUT_CLS + " tabular-nums disabled:opacity-50"} /></Field>
      </div>
      <Field label="Categoria"><select value={categoria} onChange={(e) => setCategoria(e.target.value)} className={INPUT_CLS}>{categorias.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}</select></Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Data limite"><input type="date" value={dataLimite} onChange={(e) => setDataLimite(e.target.value)} className={INPUT_CLS} /></Field>
        <Field label="Prioridade"><select value={prioridade} onChange={(e) => setPrioridade(e.target.value)} className={INPUT_CLS}><option>Alta</option><option>Média</option><option>Baixa</option></select></Field>
      </div>
      {error && <div className="text-xs text-[#E0847F] mb-3">{error}</div>}
      <BotoesModal onClose={onClose} onSalvar={submit} enviando={enviando} />
    </ModalShell>
  );
}
function GoalRow({ meta, contas, onEdit, onDelete, onDeposit }) {
  const [valor, setValor] = useState("");
  const [origem, setOrigem] = useState(contas[0] ? "conta:" + contas[0].id : "");
  const [showHist, setShowHist] = useState(false);
  const pct = (meta.valorAtual / meta.valorAlvo) * 100;
  const restante = Math.max(0, meta.valorAlvo - meta.valorAtual);
  const [enviando, enviar] = useEnvio();
  // se a conta escolhida foi apagada, volta para a primeira conta que existe
  useEffect(() => { if (!contas.some((c) => "conta:" + c.id === origem)) setOrigem(contas[0] ? "conta:" + contas[0].id : ""); }, [contas]);
  const submit = () => {
    const p = parseFloat(String(valor).replace(",", "."));
    if (!(p > 0) || !origem) return;
    enviar(async () => { if (await onDeposit(meta.id, p, origem)) setValor(""); });
  };
  const pStyle = priorityStyle(meta.prioridade);
  return (
    <div className="p-5">
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div className="min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-sm font-medium">{meta.titulo}</span>
            <span className="text-[10px] font-medium rounded-full px-2 py-0.5" style={pStyle}>{meta.prioridade}</span>
          </div>
          <div className="text-xs text-[#F1E9D8]/50 mt-1 tabular-nums">{formatMoney(meta.valorAtual)} de {formatMoney(meta.valorAlvo)} · faltam {formatMoney(restante)} · até {formatDate(meta.dataLimite)}</div>
        </div>
        <div className="flex items-center gap-1">
          <button onClick={onEdit} aria-label="Editar meta" className="text-[#F1E9D8]/40 hover:text-[#D4AF6A] transition p-1"><Icon name="pencil" className="w-4 h-4" /></button>
          <DeleteButton onConfirm={onDelete} />
        </div>
      </div>
      <div className="mt-3"><ProgressBar pct={pct} color="#D4AF6A" /></div>
      <div className="flex flex-wrap items-center gap-1.5 mt-3">
        <select value={origem} onChange={(e) => setOrigem(e.target.value)} className="bg-[#0D1917] border border-[#1E3D36] rounded-lg px-2 py-1.5 text-xs outline-none">
          {contas.map((c) => <option key={c.id} value={"conta:" + c.id}>{c.nome}</option>)}
        </select>
        <input type="number" step="0.01" placeholder="Valor" value={valor} onChange={(e) => setValor(e.target.value)} onKeyDown={(e) => e.key === "Enter" && submit()}
               className="w-24 bg-[#0D1917] border border-[#1E3D36] rounded-lg px-2 py-1.5 text-xs tabular-nums outline-none" />
        <button onClick={submit} disabled={enviando || !origem} title={!origem ? "Cadastre uma conta para fazer aportes" : undefined} className="text-xs font-semibold rounded-lg px-2.5 py-1.5 bg-[#D4AF6A]/15 text-[#D4AF6A] disabled:opacity-50">{enviando ? "Enviando…" : "Aporte rápido"}</button>
        <button onClick={() => setShowHist((s) => !s)} className="text-xs text-[#F1E9D8]/45 ml-auto">{showHist ? "Ocultar" : "Ver"} histórico ({meta.aportes.length})</button>
      </div>
      {showHist && (
        <div className="mt-2 pl-1 border-l-2 border-[#1E3D36] flex flex-col gap-1">
          {meta.aportes.slice().reverse().map((a, i) => (
            <div key={i} className="text-xs text-[#F1E9D8]/50 pl-2 flex justify-between"><span>{formatDate(a.data)}</span><span className="tabular-nums">{formatMoney(a.valor)}</span></div>
          ))}
        </div>
      )}
    </div>
  );
}
function MetasScreen({ metas, contas, categorias, onSaveMeta, onDeleteMeta, onDeposit }) {
  const [modal, setModal] = useState(null);
  const guardado = metas.reduce((s, m) => s + m.valorAtual, 0);
  const alvo = metas.reduce((s, m) => s + m.valorAlvo, 0);
  const concluidas = metas.filter((m) => m.valorAtual >= m.valorAlvo).length;
  const hoje = todayISO();
  const proxima = metas.filter((m) => m.valorAtual < m.valorAlvo && m.dataLimite && m.dataLimite >= hoje).sort((a, b) => a.dataLimite.localeCompare(b.dataLimite))[0];
  const atrasadas = metas.filter((m) => m.valorAtual < m.valorAlvo && m.dataLimite && m.dataLimite < hoje).length;
  const aportesMes = useMemo(() => {
    const meses = ultimosMeses(6);
    const somas = somarPorMes(metas.flatMap((m) => m.aportes || []), meses, (a) => a.data, (a) => a.valor);
    return meses.map((m, i) => ({ rotulo: m.rotulo, titulo: m.titulo, valores: [somas[i]] }));
  }, [metas]);
  return (
    <div className="flex flex-col gap-5">
      <div className="flex justify-end">
        <button onClick={() => setModal("new")} className="inline-flex items-center gap-2 rounded-xl bg-[#D4AF6A] text-[#0D1917] font-semibold text-sm px-4 py-2.5 hover:brightness-110 transition">
          <Icon name="plus" className="w-4 h-4" strokeWidth={2.2} /> Nova meta
        </button>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Painel titulo="Progresso geral" subtitulo="Tudo o que já foi guardado somando todas as metas">
          {metas.length ? (
            <ResumoAnel pct={alvo > 0 ? (guardado / alvo) * 100 : 0} cor={COR_OURO} centro={formatPct(alvo > 0 ? (guardado / alvo) * 100 : 0)} sub="guardado"
              linhas={[
                { nome: "Guardado", valor: formatMoney(guardado), cor: COR_OURO },
                { nome: "Falta juntar", valor: formatMoney(Math.max(0, alvo - guardado)) },
                { nome: "Metas concluídas", valor: concluidas + " de " + metas.length },
                proxima ? { nome: "Próximo prazo", valor: proxima.titulo.slice(0, 22) + (proxima.titulo.length > 22 ? "…" : "") + " · " + formatDate(proxima.dataLimite) }
                        : { nome: "Prazos vencidos", valor: String(atrasadas), destaque: atrasadas > 0 ? COR_SAIDA : undefined },
              ]} />
          ) : <SemDados texto="Crie uma meta para acompanhar o progresso." />}
        </Painel>
        <Painel titulo="Aportes por mês" subtitulo="Quanto foi guardado nas metas, últimos 6 meses">
          <GraficoColunas grupos={aportesMes} series={[{ nome: "Aportes", cor: COR_OURO }]} titulo="Aportes nas metas nos últimos 6 meses" vazio="Nenhum aporte nos últimos 6 meses." />
        </Painel>
      </div>
      <div className="rounded-2xl border border-[#1E3D36] bg-[#12241F] divide-y divide-[#1E3D36]/60">
        {metas.map((m) => <GoalRow key={m.id} meta={m} contas={contas} onEdit={() => setModal(m)} onDelete={() => onDeleteMeta(m.id)} onDeposit={onDeposit} />)}
        {metas.length === 0 && <div className="p-5 text-sm text-[#F1E9D8]/40">Nenhuma meta cadastrada.</div>}
      </div>
      {modal && <GoalModal initial={modal === "new" ? null : modal} categorias={categorias} onClose={() => setModal(null)} onSave={async (d) => { if (await onSaveMeta(d)) setModal(null); }} />}
    </div>
  );
}
