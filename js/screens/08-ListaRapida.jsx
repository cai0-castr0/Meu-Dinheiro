/* ================= Tela 8: Lista de compras rápida ================= */
function FinalizeQuickListModal({ total, contas, cartoes, categorias, onClose, onConfirm }) {
  const [origem, setOrigem] = useState(contas[0] ? "conta:" + contas[0].id : (cartoes[0] ? "cartao:" + cartoes[0].id : ""));
  const [categoria, setCategoria] = useState((categorias.find((c) => c.key === "alimentacao") || categorias[0]).key);
  const [titulo, setTitulo] = useState("Compras de mercado");
  const [enviando, enviar] = useEnvio();
  return (
    <ModalShell title="Finalizar e confirmar lista" onClose={onClose}>
      <div className="text-center mb-4"><div className="text-xs text-[#F1E9D8]/60">Total a lançar no extrato</div><div className="text-2xl font-semibold tabular-nums">{formatMoney(total)}</div></div>
      <Field label="Título da transação"><input value={titulo} onChange={(e) => setTitulo(e.target.value)} className={INPUT_CLS} /></Field>
      <Field label="Categoria"><select value={categoria} onChange={(e) => setCategoria(e.target.value)} className={INPUT_CLS}>{categorias.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}</select></Field>
      <Field label="Abater da conta ou cartão"><OrigemSelect value={origem} onChange={setOrigem} contas={contas} cartoes={cartoes} allowCartao={true} /></Field>
      <div className="flex items-center gap-2 mt-2">
        <button onClick={onClose} className="flex-1 rounded-xl py-2.5 text-sm font-medium border border-[#1E3D36] text-[#F1E9D8]/70">Cancelar</button>
        <button disabled={enviando || !origem} onClick={() => enviar(() => onConfirm({ origemValue: origem, categoria, titulo: titulo.trim() || "Compras de mercado" }))} className="flex-1 rounded-xl py-2.5 text-sm font-semibold bg-[#D4AF6A] text-[#0D1917] hover:brightness-110 transition disabled:opacity-60">{enviando ? "Lançando…" : "Confirmar"}</button>
      </div>
    </ModalShell>
  );
}
/* Preço de um item da lista. O campo guarda o texto como foi digitado ("13,40")
   e manda para o banco o número já convertido (13.4), ou null se ficar vazio. */
function PrecoItem({ valorReal, onChange }) {
  const [texto, setTexto] = useState(valorParaCampo(valorReal));
  useEffect(() => {
    const atual = parseValor(texto);
    const novo = valorReal === null || valorReal === undefined || valorReal === "" ? NaN : Number(valorReal);
    if (!(Number.isNaN(atual) && Number.isNaN(novo)) && atual !== novo) setTexto(valorParaCampo(valorReal));
  }, [valorReal]);
  const mudar = (t) => {
    setTexto(t);
    const v = parseValor(t);
    onChange(t.trim() === "" ? null : Number.isFinite(v) ? v : null);
  };
  return <CampoValor compacto placeholder="0,00" valor={texto} onChange={mudar}
                     className="w-28 bg-[#0D1917] border border-[#1E3D36] rounded-lg pl-7 pr-2 py-1.5 text-sm tabular-nums outline-none" />;
}
function ComprasRapidasScreen({ comprasRapidas, contas, cartoes, categorias, onAddQuick, onUpdateQuickValor, onToggleQuick, onRemoveQuick, onFinalize }) {
  const [nome, setNome] = useState("");
  const [qtd, setQtd] = useState("1");
  const [showFinalize, setShowFinalize] = useState(false);
  const total = comprasRapidas.filter((i) => i.marcado).reduce((s, i) => s + (Number(i.valorReal) || 0), 0);
  const anyMarcado = comprasRapidas.some((i) => i.marcado);
  const comValor = comprasRapidas.filter((i) => Number.isFinite(Number(i.valorReal)) && Number(i.valorReal) > 0);
  const itensValor = [...comValor].sort((a, b) => Number(b.valorReal) - Number(a.valorReal)).slice(0, 6)
    .map((i) => ({ rotulo: i.nome + " ×" + i.quantidade, valor: Number(i.valorReal), cor: i.marcado ? COR_ENTRADA : COR_NEUTRA, detalhe: i.marcado ? "no carrinho" : undefined }));
  const marcados = comprasRapidas.filter((i) => i.marcado).length;
  const totalComValor = comValor.reduce((s, i) => s + Number(i.valorReal), 0);
  const add = () => { if (!nome.trim()) return; onAddQuick({ nome: nome.trim(), quantidade: Number(qtd) || 1 }); setNome(""); setQtd("1"); };
  return (
    <div className="flex flex-col gap-5">
      <div className="rounded-2xl border border-[#1E3D36] bg-[#12241F] p-4 flex flex-wrap items-center gap-2">
        <input value={nome} onChange={(e) => setNome(e.target.value)} onKeyDown={(e) => e.key === "Enter" && add()} aria-label="Item" placeholder="Item (ex: Arroz)" className="flex-1 min-w-[140px] bg-[#0D1917] border border-[#1E3D36] rounded-lg px-3 py-2 text-sm outline-none" />
        <input type="number" min="1" aria-label="Quantidade" value={qtd} onChange={(e) => setQtd(e.target.value)} className="w-20 bg-[#0D1917] border border-[#1E3D36] rounded-lg px-2.5 py-2 text-sm tabular-nums outline-none" />
        <button onClick={add} aria-label="Adicionar item" className="rounded-lg p-2 bg-[#D4AF6A] text-[#0D1917] hover:brightness-110 transition"><Icon name="plus" className="w-4 h-4" strokeWidth={2.4} /></button>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Painel titulo="Andamento da lista" subtitulo="Itens já pegos (marcados)">
          {comprasRapidas.length ? (
            <ResumoAnel pct={(marcados / comprasRapidas.length) * 100} cor={COR_ENTRADA} centro={marcados + "/" + comprasRapidas.length} sub="no carrinho"
              linhas={[
                { nome: "Total marcado", valor: formatMoney(total), cor: COR_ENTRADA },
                { nome: "Total com preço", valor: formatMoney(totalComValor) },
                { nome: "Itens sem preço", valor: String(comprasRapidas.length - comValor.length) },
                { nome: "Faltam pegar", valor: String(comprasRapidas.length - marcados) },
              ]} />
          ) : <SemDados texto="Adicione itens para acompanhar a lista." />}
        </Painel>
        <Painel titulo="Itens mais caros" subtitulo={comValor.length > 6 ? "Os 6 maiores preços digitados" : "Preços digitados na lista"}>
          <BarrasHorizontais itens={itensValor} titulo="Itens mais caros da lista" vazio="Digite o preço dos itens para ver o gráfico." />
        </Painel>
      </div>
      <div className="rounded-2xl border border-[#1E3D36] bg-[#12241F] divide-y divide-[#1E3D36]/60">
        {comprasRapidas.map((it) => (
          <div key={it.id} className="flex items-center gap-3 p-3.5">
            <button onClick={() => onToggleQuick(it.id)} aria-label={(it.marcado ? "Desmarcar " : "Marcar: ") + it.nome} aria-pressed={!!it.marcado} className={"w-5 h-5 rounded-md border flex items-center justify-center shrink-0 transition " + (it.marcado ? "bg-[#7FBFA0] border-[#7FBFA0] text-[#0D1917]" : "border-[#1E3D36] text-transparent")}>
              <Icon name="check" className="w-3.5 h-3.5" strokeWidth={2.4} />
            </button>
            <div className={"flex-1 text-sm" + (it.marcado ? " line-through text-[#F1E9D8]/60" : "")}>{it.nome} <span className="text-[#F1E9D8]/60">×{it.quantidade}</span></div>
            <div className="relative">
              <span className="absolute left-2.5 top-1/2 -translate-y-1/2 text-xs text-[#F1E9D8]/60 z-[1] pointer-events-none">R$</span>
              <PrecoItem valorReal={it.valorReal} onChange={(v) => onUpdateQuickValor(it.id, v)} />
            </div>
            <button onClick={() => onRemoveQuick(it.id)} aria-label="Remover item" className="text-[#F1E9D8]/30 hover:text-[#E0847F] transition p-1"><Icon name="x" className="w-4 h-4" /></button>
          </div>
        ))}
        {comprasRapidas.length === 0 && <div className="p-5 text-sm text-[#F1E9D8]/60">Lista vazia — adicione itens acima.</div>}
      </div>
      <div className="flex items-center justify-between rounded-2xl border border-[#1E3D36] bg-[#12241F] p-4">
        <div><div className="text-xs text-[#F1E9D8]/60">Total marcado</div><div className="text-lg font-semibold tabular-nums">{formatMoney(total)}</div></div>
        <button disabled={!anyMarcado} onClick={() => setShowFinalize(true)} className={"rounded-xl px-4 py-2.5 text-sm font-semibold transition " + (anyMarcado ? "bg-[#D4AF6A] text-[#0D1917] hover:brightness-110" : "bg-[#1E3D36] text-[#F1E9D8]/30 cursor-not-allowed")}>
          Finalizar e confirmar lista
        </button>
      </div>
      {showFinalize && <FinalizeQuickListModal total={total} contas={contas} cartoes={cartoes} categorias={categorias} onClose={() => setShowFinalize(false)} onConfirm={async (d) => { if (await onFinalize(d)) setShowFinalize(false); }} />}
    </div>
  );
}
