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
/* Pagamento da fatura: sai da conta escolhida e libera o limite. O valor começa com tudo o que está
   utilizado; quem paga só a fatura fechada (ou uma parte) muda o número. */
function PagamentoModal({ cartao, contas, onClose, onSave }) {
  const [valor, setValor] = useState(valorParaCampo(cartao.limiteUsado));
  const [contaId, setContaId] = useState(contas[0] ? String(contas[0].id) : "");
  const [data, setData] = useState(todayISO());
  const [error, setError] = useState("");
  const [enviando, enviar] = useEnvio();
  const conta = contas.find((c) => String(c.id) === contaId);
  const pago = parseValor(valor);
  const submit = () => {
    if (!conta) { setError("Escolha a conta de onde sai o pagamento."); return; }
    if (!(pago > 0)) { setError("Informe um valor válido."); return; }
    if (pago > cartao.limiteUsado + 0.001) { setError("O pagamento não pode ser maior que o valor utilizado (" + formatMoney(cartao.limiteUsado) + ")."); return; }
    if (!data) { setError("Informe a data do pagamento."); return; }
    enviar(() => onSave({ valor: pago, contaId: conta.id, data }));
  };
  return (
    <ModalShell title={"Pagar fatura · " + cartao.nome} onClose={onClose}>
      <Field label="Conta de onde sai o dinheiro">
        <select autoFocus aria-label="Conta do pagamento" value={contaId} onChange={(e) => setContaId(e.target.value)} className={INPUT_CLS}>
          {contas.map((c) => <option key={c.id} value={c.id}>{c.nome} ({formatMoney(c.saldo)})</option>)}
        </select>
      </Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Valor pago"><CampoValor aria-label="Valor pago" valor={valor} onChange={setValor} className={INPUT_CLS + " tabular-nums"} /></Field>
        <Field label="Data"><CampoData valor={data} onChange={setData} /></Field>
      </div>
      <div className="text-xs text-[#F1E9D8]/60 -mt-2 mb-4">Utilizado no cartão: {formatMoney(cartao.limiteUsado)}. O pagamento não conta como despesa nova, porque as compras já foram lançadas.</div>
      {conta && pago > conta.saldo && <div className="text-xs text-[#E0A75E] mb-3">Essa conta vai ficar com saldo negativo: {formatMoney(conta.saldo - pago)}.</div>}
      {error && <div className="text-xs text-[#E0847F] mb-3">{error}</div>}
      <BotoesModal onClose={onClose} onSalvar={submit} enviando={enviando} />
    </ModalShell>
  );
}
/* Botão de pagar e histórico de pagamentos de um cartão. */
function PagamentosCartao({ cartao, contas, onPagar, onDesfazer }) {
  const [aberto, setAberto] = useState(false);
  const pagamentos = cartao.pagamentos || [];
  const nomeConta = (id) => (contas.find((c) => c.id === id) || { nome: "conta removida" }).nome;
  if (cartao.sincronizada && !pagamentos.length) return null; // o limite desse cartão já vem do banco
  const bloqueio = cartao.limiteUsado <= 0 ? "Nada a pagar neste cartão" : !contas.length ? "Cadastre uma conta para pagar a fatura" : "";
  return (
    <div className="mt-4 pt-3 border-t border-[#1E3D36]">
      <div className="flex items-center justify-between gap-2">
        {!cartao.sincronizada && <button onClick={onPagar} disabled={!!bloqueio} title={bloqueio || undefined} className="text-xs font-semibold rounded-lg px-2.5 py-1.5 bg-[#D4AF6A]/15 text-[#D4AF6A] disabled:opacity-50">Pagar fatura</button>}
        {pagamentos.length > 0 && <button onClick={() => setAberto((a) => !a)} aria-expanded={aberto} className="text-xs text-[#F1E9D8]/60 ml-auto">{aberto ? "Ocultar" : "Ver"} pagamentos ({pagamentos.length})</button>}
      </div>
      {aberto && pagamentos.length > 0 && (
        <div className="mt-2 max-h-48 overflow-y-auto divide-y divide-[#1E3D36]/60" role="region" aria-label={"Pagamentos de " + cartao.nome} tabIndex={0}>
          {pagamentos.slice().reverse().map((p) => (
            <div key={p.id} className="flex items-center gap-2 py-1 text-xs text-[#F1E9D8]/60">
              <span className="tabular-nums shrink-0">{formatDate(p.data)}</span>
              <span className="flex-1 min-w-0 truncate">{nomeConta(p.contaId)}</span>
              <span className="tabular-nums shrink-0">{formatMoney(p.valor)}</span>
              <DeleteButton onConfirm={() => onDesfazer(p.id)} />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
function CartoesScreen({ cartoes, contas, transacoes, onSaveCartao, onDeleteCartao, onPagarFatura, onDesfazerPagamento }) {
  const [pagando, setPagando] = useState(null); // cartão com o formulário de pagamento aberto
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
              <PagamentosCartao cartao={c} contas={contas} onPagar={() => setPagando(c)} onDesfazer={(p) => onDesfazerPagamento(c.id, p)} />
            </div>
          );
        })}
        {cartoes.length === 0 && <div className="text-sm text-[#F1E9D8]/60">Nenhum cartão cadastrado.</div>}
      </div>
      {pagando && <PagamentoModal cartao={pagando} contas={contas} onClose={() => setPagando(null)} onSave={async (d) => { if (await onPagarFatura(pagando.id, d)) setPagando(null); }} />}
      {modal && <CardModal initial={modal === "new" ? null : modal} onClose={() => setModal(null)} onSave={async (d) => { if (await onSaveCartao(d)) setModal(null); }} />}
    </div>
  );
}
