/* ================= Tela 2: Contas bancárias ================= */
function AccountModal({ initial, onClose, onSave }) {
  const [nome, setNome] = useState(initial?.nome || "");
  const [saldo, setSaldo] = useState(initial ? valorParaCampo(initial.saldo) : "0,00");
  const [error, setError] = useState("");
  const [enviando, enviar] = useEnvio();
  const submit = () => {
    const v = parseValor(saldo);
    if (!nome.trim()) { setError("Informe o nome da conta."); return; }
    if (isNaN(v)) { setError("Informe um saldo válido."); return; }
    enviar(() => onSave({ id: initial?.id, nome: nome.trim(), saldo: v }));
  };
  return (
    <ModalShell title={initial ? "Editar conta" : "Nova conta"} onClose={onClose}>
      <Field label="Nome da conta"><input autoFocus value={nome} onChange={(e) => setNome(e.target.value)} placeholder="Ex: Nubank, Itaú, Dinheiro" className={INPUT_CLS} /></Field>
      <Field label={initial ? "Saldo atual" : "Saldo inicial"}><CampoValor valor={saldo} onChange={setSaldo} negativo className={INPUT_CLS + " tabular-nums"} /></Field>
      {initial?.sincronizada && <div className="text-xs text-[#F1E9D8]/45 -mt-2 mb-4">Esta conta vem do banco: o saldo volta a ser o do extrato na próxima sincronização. O nome fica como você deixar.</div>}
      {initial && !initial.sincronizada && <div className="text-xs text-[#F1E9D8]/45 -mt-2 mb-4">Isto ajusta o saldo da conta. As transações já lançadas continuam valendo: se apagar uma depois, o valor dela volta para este saldo.</div>}
      {error && <div className="text-xs text-[#E0847F] mb-3">{error}</div>}
      <BotoesModal onClose={onClose} onSalvar={submit} enviando={enviando} />
    </ModalShell>
  );
}
/* Uma conta da lista. Clicando nela abre o extrato da conta: entradas e saídas
   detalhadas, com filtro de período e de tipo, e o atalho para a tela de Transações. */
const PERIODOS_CONTA = [
  { valor: "mes", nome: "Este mês" },
  { valor: "90", nome: "Últimos 90 dias" },
  { valor: "tudo", nome: "Todo o período" },
];
function AccountRow({ conta, transacoes, cats, aberta, onAlternar, onEditar, onApagar, navegar }) {
  const [periodo, setPeriodo] = useState("mes");
  const [tipo, setTipo] = useState("todas");
  const [qtd, setQtd] = useState(10);
  const daConta = useMemo(() => transacoes.filter((t) => t.origemTipo === "conta" && t.origemId === conta.id)
    .sort((a, b) => b.data.localeCompare(a.data) || b.id - a.id), [transacoes, conta.id]);
  const doMes = daConta.filter((t) => isCurrentMonth(t.data));
  const entMes = doMes.filter((t) => t.tipo === "income").reduce((s, t) => s + t.valor, 0);
  const saiMes = doMes.filter((t) => t.tipo === "expense").reduce((s, t) => s + t.valor, 0);
  const noPeriodo = useMemo(() => {
    const corte = new Date(); corte.setHours(0, 0, 0, 0); corte.setDate(corte.getDate() - 90);
    return daConta.filter((t) => periodo === "tudo" || (periodo === "mes" ? isCurrentMonth(t.data) : new Date(t.data + "T00:00:00") >= corte));
  }, [daConta, periodo]);
  const entradas = noPeriodo.filter((t) => t.tipo === "income");
  const saidas = noPeriodo.filter((t) => t.tipo === "expense");
  const totEnt = entradas.reduce((s, t) => s + t.valor, 0);
  const totSai = saidas.reduce((s, t) => s + t.valor, 0);
  const lista = tipo === "income" ? entradas : tipo === "expense" ? saidas : noPeriodo;
  const verTudo = () => navegar("transacoes", {
    origem: "conta:" + conta.id,
    periodo: periodo === "mes" ? "mes:" + chaveMes(new Date()) : periodo,
    tipo: tipo,
  });
  const resumo = (rotulo, valor, cor, sinal) => (
    <div className="rounded-xl bg-[#0D1917] border border-[#1E3D36] px-3 py-2.5 min-w-0">
      <div className="text-[11px] text-[#F1E9D8]/45">{rotulo}</div>
      <div className="text-sm font-semibold tabular-nums truncate" style={{ color: cor }}>{sinal}{formatMoney(valor)}</div>
    </div>
  );
  return (
    <div>
      <div className="flex items-center gap-2 sm:gap-3 p-3 sm:p-4">
        <button onClick={onAlternar} aria-expanded={aberta} className="flex-1 min-w-0 flex items-center gap-3 text-left group">
          <div className="hidden sm:flex w-9 h-9 rounded-full bg-[#D4AF6A]/12 text-[#D4AF6A] items-center justify-center shrink-0"><Icon name="bank" className="w-4 h-4" /></div>
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 min-w-0"><span className="text-sm font-medium truncate group-hover:text-[#D4AF6A] transition">{conta.nome}</span>{conta.sincronizada && <SeloBanco titulo="Saldo e transações vêm da sincronização com o banco" />}</div>
            <div className="text-xs text-[#F1E9D8]/45 tabular-nums mt-0.5 truncate">
              <span className="hidden sm:inline">Este mês: </span> <span className="text-[#7FBFA0]">+{formatMoney(entMes)}</span> · <span className="text-[#E0847F]">-{formatMoney(saiMes)}</span>
            </div>
          </div>
          <div className="text-sm font-semibold tabular-nums shrink-0" style={{ color: conta.saldo >= 0 ? "#7FBFA0" : "#E0847F" }}>{formatMoney(conta.saldo)}</div>
          <Icon name="chevronDown" className={"w-4 h-4 shrink-0 text-[#F1E9D8]/40 transition-transform duration-300 " + (aberta ? "rotate-180" : "")} />
        </button>
        <button onClick={onEditar} aria-label="Editar conta" className="text-[#F1E9D8]/40 hover:text-[#D4AF6A] transition p-1"><Icon name="pencil" className="w-4 h-4" /></button>
        <DeleteButton onConfirm={onApagar} />
      </div>
      {aberta && (
        <div className="px-4 pb-4 sm:pl-16" style={{ animation: "dicaIn .2s ease" }}>
          <div className="flex flex-wrap items-center gap-2 mb-3">
            <select value={periodo} onChange={(e) => { setPeriodo(e.target.value); setQtd(10); }} className="bg-[#0D1917] border border-[#1E3D36] rounded-lg px-2.5 py-1.5 text-xs outline-none">
              {PERIODOS_CONTA.map((p) => <option key={p.valor} value={p.valor}>{p.nome}</option>)}
            </select>
            <div className="flex rounded-lg border border-[#1E3D36] overflow-hidden text-xs">
              {[["todas", "Tudo"], ["income", "Receitas"], ["expense", "Despesas"]].map(([v, n]) => (
                <button key={v} onClick={() => { setTipo(v); setQtd(10); }} className={"px-2.5 py-1.5 transition " + (tipo === v ? "bg-[#D4AF6A]/15 text-[#D4AF6A] font-medium" : "text-[#F1E9D8]/55 hover:bg-white/[0.03]")}>{n}</button>
              ))}
            </div>
          </div>
          <div className="grid grid-cols-3 gap-2 mb-3">
            {resumo("Receitas", totEnt, "#7FBFA0", "+")}
            {resumo("Despesas", totSai, "#E0847F", "-")}
            {resumo("Resultado", totEnt - totSai, totEnt - totSai >= 0 ? "#7FBFA0" : "#E0847F", totEnt - totSai >= 0 ? "+" : "")}
          </div>
          <div className="rounded-xl border border-[#1E3D36] divide-y divide-[#1E3D36]/60">
            {lista.slice(0, qtd).map((t) => {
              const cat = cats[t.categoria] || { label: t.categoria, color: COR_NEUTRA };
              const ent = t.tipo === "income";
              return (
                <div key={t.id} className="flex items-center gap-3 px-3 py-2.5">
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 min-w-0"><span className="text-sm truncate">{t.titulo}</span>{t.sincronizada && <SeloBanco />}</div>
                    <div className="flex items-center gap-1.5 text-xs text-[#F1E9D8]/45 mt-0.5"><span className="w-2 h-2 rounded-full shrink-0" style={{ background: cat.color }} />{cat.label} · {formatDate(t.data)}</div>
                  </div>
                  <div className="text-sm font-semibold tabular-nums shrink-0" style={{ color: ent ? "#7FBFA0" : "#E0847F" }}>{ent ? "+" : "-"}{formatMoney(t.valor)}</div>
                </div>
              );
            })}
            {lista.length === 0 && <div className="px-3 py-4 text-xs text-[#F1E9D8]/40">Nenhuma {tipo === "income" ? "receita" : tipo === "expense" ? "despesa" : "transação"} nesta conta no período.</div>}
          </div>
          <div className="flex flex-wrap items-center gap-3 mt-2.5 text-xs">
            {lista.length > qtd && <button onClick={() => setQtd((q) => q + 10)} className="text-[#F1E9D8]/60 hover:text-[#D4AF6A] transition">Mostrar mais ({lista.length - qtd} restantes)</button>}
            <button onClick={verTudo} className="ml-auto inline-flex items-center gap-1 text-[#D4AF6A] font-medium hover:underline">Abrir em Transações <Icon name="chevronRight" className="w-3 h-3" strokeWidth={2.2} /></button>
          </div>
        </div>
      )}
    </div>
  );
}
/* Faixa da sincronização com os bancos: botão, quando foi a última e avisos. */
function quandoFoi(dataHora) {
  const [d, h] = dataHora.split(" ");
  const o = new Date(); o.setDate(o.getDate() - 1);
  const ontem = o.getFullYear() + "-" + String(o.getMonth() + 1).padStart(2, "0") + "-" + String(o.getDate()).padStart(2, "0");
  const dia = d === todayISO() ? "hoje" : d === ontem ? "ontem" : "em " + formatDate(d);
  return dia + " às " + h.slice(0, 5);
}
function FaixaSincronizacao({ sincronizacao, onSincronizar }) {
  const [enviando, enviar] = useEnvio();
  const ultima = sincronizacao?.ultima;
  const configurada = sincronizacao?.configurada;
  return (
    <div className="rounded-2xl border border-[#1E3D36] bg-[#12241F] p-4 flex flex-wrap items-center gap-3">
      <div className="w-9 h-9 rounded-full bg-[#6FC2C6]/12 text-[#6FC2C6] flex items-center justify-center shrink-0"><Icon name="sync" className={"w-4 h-4" + (enviando ? " animate-spin" : "")} /></div>
      <div className="flex-1 min-w-[200px]">
        <div className="text-sm font-medium">Sincronização com os bancos</div>
        <div className="text-xs text-[#F1E9D8]/50 mt-0.5">
          {!configurada ? "Ainda não configurada. Crie o arquivo dados/pluggy.json (passo a passo no README)."
            : enviando ? "Buscando contas, cartões e transações nos bancos…"
            : ultima ? "Última: " + quandoFoi(ultima.quando) + " · " + ultima.novas + (ultima.novas === 1 ? " transação nova" : " transações novas")
            : "Configurada. Clique em Sincronizar para trazer os dados pela primeira vez."}
        </div>
        {configurada && !enviando && ultima && ultima.avisos.map((a) => <div key={a} className="text-xs text-[#D4AF6A] mt-1">{a}</div>)}
        {MODO_DEMO && <div className="text-xs text-[#F1E9D8]/40 mt-1">Na demonstração, os dados vêm de um banco fictício (Banco Exemplo). Na versão pessoal, vêm dos seus bancos pelo Open Finance.</div>}
      </div>
      <button onClick={() => enviar(onSincronizar)} disabled={enviando} className="inline-flex items-center gap-2 rounded-xl border border-[#6FC2C6]/40 text-[#6FC2C6] font-semibold text-sm px-4 py-2 hover:bg-[#6FC2C6]/10 transition disabled:opacity-50">
        <Icon name="sync" className="w-4 h-4" strokeWidth={2.2} /> {enviando ? "Sincronizando…" : "Sincronizar"}
      </button>
    </div>
  );
}
function ContasScreen({ contas, transacoes, categorias, sincronizacao, onSincronizar, onSaveConta, onDeleteConta, navegar }) {
  const [modal, setModal] = useState(null);
  const [aberta, setAberta] = useState(null); // id da conta com o extrato aberto
  const cats = catMap(categorias);
  const saldoGeral = contas.reduce((s, c) => s + c.saldo, 0);
  // a fatia é calculada só sobre as contas com saldo positivo, para nunca passar de 100%
  const somaPositivos = contas.reduce((s, c) => s + Math.max(0, c.saldo), 0);
  const saldos = useMemo(() => [...contas].sort((a, b) => b.saldo - a.saldo)
    .map((c) => ({ rotulo: c.nome, valor: c.saldo, cor: c.saldo < 0 ? COR_SAIDA : COR_OURO,
                   detalhe: somaPositivos > 0 && c.saldo > 0 ? formatPct((c.saldo / somaPositivos) * 100) : undefined })), [contas, somaPositivos]);
  const movimento = useMemo(() => fluxoMensal(transacoes, (t) => t.origemTipo === "conta").map((g) => {
    const doMes = transacoes.filter((t) => t.origemTipo === "conta" && t.data.slice(0, 7) === g.chave);
    return { ...g, detalhes: [...maioresTransacoes(doMes.filter((t) => t.tipo === "income"), 3), ...maioresTransacoes(doMes.filter((t) => t.tipo === "expense"), 3)],
             onVerMais: doMes.length ? () => navegar("transacoes", { periodo: "mes:" + g.chave }) : undefined };
  }), [transacoes]);
  return (
    <div className="flex flex-col gap-5">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div><div className="text-xs text-[#F1E9D8]/50">Saldo total</div><div className="text-2xl font-semibold tabular-nums" style={{ color: saldoGeral < 0 ? "#E0847F" : undefined }}>{formatMoney(saldoGeral)}</div></div>
        <button onClick={() => setModal("new")} className="inline-flex items-center gap-2 rounded-xl bg-[#D4AF6A] text-[#0D1917] font-semibold text-sm px-4 py-2.5 hover:brightness-110 transition">
          <Icon name="plus" className="w-4 h-4" strokeWidth={2.2} /> Nova conta
        </button>
      </div>
      <FaixaSincronizacao sincronizacao={sincronizacao} onSincronizar={onSincronizar} />
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Painel titulo="Saldo por conta" subtitulo="Quanto cada conta tem hoje e a fatia de cada uma no saldo positivo">
          <BarrasHorizontais itens={saldos} titulo="Saldo por conta" vazio="Cadastre uma conta para ver o gráfico." />
        </Painel>
        <Painel titulo="Movimento das contas" subtitulo="Entradas e saídas pagas com conta, últimos 6 meses">
          <GraficoColunas grupos={movimento} series={SERIES_FLUXO} titulo="Movimento das contas nos últimos 6 meses" vazio="Nenhuma transação em conta nos últimos 6 meses." />
        </Painel>
      </div>
      <div className="text-sm text-[#F1E9D8]/45 -mb-2">Clique numa conta para ver as receitas e despesas dela</div>
      <div className="rounded-2xl border border-[#1E3D36] bg-[#12241F] divide-y divide-[#1E3D36]/60">
        {contas.map((c) => (
          <AccountRow key={c.id} conta={c} transacoes={transacoes} cats={cats} aberta={aberta === c.id} navegar={navegar}
                      onAlternar={() => setAberta((a) => (a === c.id ? null : c.id))} onEditar={() => setModal(c)} onApagar={() => onDeleteConta(c.id)} />
        ))}
        {contas.length === 0 && <div className="p-5 text-sm text-[#F1E9D8]/40">Nenhuma conta cadastrada.</div>}
      </div>
      {modal && <AccountModal initial={modal === "new" ? null : modal} onClose={() => setModal(null)} onSave={async (d) => { if (await onSaveConta(d)) setModal(null); }} />}
    </div>
  );
}
