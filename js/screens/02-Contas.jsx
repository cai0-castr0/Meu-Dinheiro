/* ================= Tela 2: Contas bancárias ================= */
function AccountModal({ initial, onClose, onSave }) {
  const [nome, setNome] = useState(initial?.nome || "");
  const [saldo, setSaldo] = useState(initial ? String(initial.saldo) : "0");
  const [error, setError] = useState("");
  const [enviando, enviar] = useEnvio();
  const submit = () => {
    const v = parseFloat(String(saldo).replace(",", "."));
    if (!nome.trim()) { setError("Informe o nome da conta."); return; }
    if (isNaN(v)) { setError("Informe um saldo válido."); return; }
    enviar(() => onSave({ id: initial?.id, nome: nome.trim(), saldo: v }));
  };
  return (
    <ModalShell title={initial ? "Editar conta" : "Nova conta"} onClose={onClose}>
      <Field label="Nome da conta"><input autoFocus value={nome} onChange={(e) => setNome(e.target.value)} placeholder="Ex: Nubank, Itaú, Dinheiro" className={INPUT_CLS} /></Field>
      <Field label={initial ? "Saldo atual" : "Saldo inicial"}><input type="number" step="0.01" value={saldo} onChange={(e) => setSaldo(e.target.value)} className={INPUT_CLS + " tabular-nums"} /></Field>
      {initial && <div className="text-xs text-[#F1E9D8]/45 -mt-2 mb-4">Isto ajusta o saldo da conta. As transações já lançadas continuam valendo: se apagar uma depois, o valor dela volta para este saldo.</div>}
      {error && <div className="text-xs text-[#E0847F] mb-3">{error}</div>}
      <BotoesModal onClose={onClose} onSalvar={submit} enviando={enviando} />
    </ModalShell>
  );
}
function ContasScreen({ contas, transacoes, onSaveConta, onDeleteConta }) {
  const [modal, setModal] = useState(null);
  const saldoGeral = contas.reduce((s, c) => s + c.saldo, 0);
  // a fatia é calculada só sobre as contas com saldo positivo, para nunca passar de 100%
  const somaPositivos = contas.reduce((s, c) => s + Math.max(0, c.saldo), 0);
  const saldos = useMemo(() => [...contas].sort((a, b) => b.saldo - a.saldo)
    .map((c) => ({ rotulo: c.nome, valor: c.saldo, cor: c.saldo < 0 ? COR_SAIDA : COR_OURO,
                   detalhe: somaPositivos > 0 && c.saldo > 0 ? formatPct((c.saldo / somaPositivos) * 100) : undefined })), [contas, somaPositivos]);
  const movimento = useMemo(() => fluxoMensal(transacoes, (t) => t.origemTipo === "conta"), [transacoes]);
  return (
    <div className="flex flex-col gap-5">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div><div className="text-xs text-[#F1E9D8]/50">Saldo total</div><div className="text-2xl font-semibold tabular-nums" style={{ color: saldoGeral < 0 ? "#E0847F" : undefined }}>{formatMoney(saldoGeral)}</div></div>
        <button onClick={() => setModal("new")} className="inline-flex items-center gap-2 rounded-xl bg-[#D4AF6A] text-[#0D1917] font-semibold text-sm px-4 py-2.5 hover:brightness-110 transition">
          <Icon name="plus" className="w-4 h-4" strokeWidth={2.2} /> Nova conta
        </button>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Painel titulo="Saldo por conta" subtitulo="Quanto cada conta tem hoje e a fatia de cada uma no saldo positivo">
          <BarrasHorizontais itens={saldos} titulo="Saldo por conta" vazio="Cadastre uma conta para ver o gráfico." />
        </Painel>
        <Painel titulo="Movimento das contas" subtitulo="Entradas e saídas pagas com conta, últimos 6 meses">
          <GraficoColunas grupos={movimento} series={SERIES_FLUXO} titulo="Movimento das contas nos últimos 6 meses" vazio="Nenhuma transação em conta nos últimos 6 meses." />
        </Painel>
      </div>
      <div className="rounded-2xl border border-[#1E3D36] bg-[#12241F] divide-y divide-[#1E3D36]/60">
        {contas.map((c) => (
          <div key={c.id} className="flex items-center gap-3 p-4">
            <div className="w-9 h-9 rounded-full bg-[#D4AF6A]/12 text-[#D4AF6A] flex items-center justify-center shrink-0"><Icon name="bank" className="w-4 h-4" /></div>
            <div className="flex-1 min-w-0 text-sm font-medium">{c.nome}</div>
            <div className="text-sm font-semibold tabular-nums" style={{ color: c.saldo >= 0 ? "#7FBFA0" : "#E0847F" }}>{formatMoney(c.saldo)}</div>
            <button onClick={() => setModal(c)} aria-label="Editar conta" className="text-[#F1E9D8]/40 hover:text-[#D4AF6A] transition p-1"><Icon name="pencil" className="w-4 h-4" /></button>
            <DeleteButton onConfirm={() => onDeleteConta(c.id)} />
          </div>
        ))}
        {contas.length === 0 && <div className="p-5 text-sm text-[#F1E9D8]/40">Nenhuma conta cadastrada.</div>}
      </div>
      {modal && <AccountModal initial={modal === "new" ? null : modal} onClose={() => setModal(null)} onSave={async (d) => { if (await onSaveConta(d)) setModal(null); }} />}
    </div>
  );
}
