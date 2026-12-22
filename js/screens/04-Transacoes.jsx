/* ================= Tela 4: Transações ================= */
const DIA_MS = 86400000;
function diasEntre(a, b) { return Math.round((Date.UTC(b.getFullYear(), b.getMonth(), b.getDate()) - Date.UTC(a.getFullYear(), a.getMonth(), a.getDate())) / DIA_MS); }
function ddmm(d) { return String(d.getDate()).padStart(2, "0") + "/" + String(d.getMonth() + 1).padStart(2, "0"); }
/* Resultado (entradas menos saídas) acumulado ao longo do período filtrado.
   Até 31 dias mostra dia a dia; até 120 dias, por semana; depois por mês (ou por ano, se for muito longo). */
function resultadoAcumulado(lista, periodo, intervalo = {}) {
  if (!lista.length) return [];
  const datas = lista.map((t) => new Date(t.data + "T00:00:00"));
  const hoje = new Date(); hoje.setHours(0, 0, 0, 0);
  let inicio, fim;
  const mes = mesDoPeriodo(periodo);
  if (mes) {
    // um mês só: do dia 1 até o último dia (ou até hoje, se for o mês atual)
    inicio = new Date(mes.ano, mes.mes - 1, 1);
    const ultimoDia = new Date(mes.ano, mes.mes, 0);
    fim = ultimoDia < hoje ? ultimoDia : new Date(Math.max(hoje.getTime(), ...datas.map((d) => d.getTime())));
  } else if (periodo === "intervalo") {
    // intervalo escolhido: começa em "De" (ou na transação mais antiga) e vai até "Até" (ou a mais nova)
    inicio = intervalo.de ? new Date(intervalo.de + "T00:00:00") : new Date(Math.min(...datas));
    fim = intervalo.ate ? new Date(intervalo.ate + "T00:00:00") : new Date(Math.max(...datas.map((d) => d.getTime())));
    if (fim < inicio) return [];
  } else {
    if (periodo === "tudo") inicio = new Date(Math.min(...datas));
    else { inicio = new Date(hoje); inicio.setDate(inicio.getDate() - Number(periodo)); }
    fim = new Date(Math.max(hoje.getTime(), ...datas.map((d) => d.getTime())));
  }
  const dias = diasEntre(inicio, fim);
  const meses = (fim.getFullYear() - inicio.getFullYear()) * 12 + fim.getMonth() - inicio.getMonth();
  const anosDiferentes = fim.getFullYear() !== inicio.getFullYear();
  let baldes, indice;
  if (dias <= 31) {
    baldes = Array.from({ length: dias + 1 }, (_, i) => { const d = new Date(inicio); d.setDate(d.getDate() + i); return { rotulo: ddmm(d), titulo: formatDate(todayISOde(d)) }; });
    indice = (d) => diasEntre(inicio, d);
  } else if (dias <= 120) {
    baldes = Array.from({ length: Math.floor(dias / 7) + 1 }, (_, i) => { const d = new Date(inicio); d.setDate(d.getDate() + i * 7); return { rotulo: ddmm(d), titulo: "Semana de " + ddmm(d) }; });
    indice = (d) => Math.floor(diasEntre(inicio, d) / 7);
  } else if (meses <= 36) {
    baldes = Array.from({ length: meses + 1 }, (_, i) => { const d = new Date(inicio.getFullYear(), inicio.getMonth() + i, 1); return { rotulo: MESES_CURTOS[d.getMonth()] + (anosDiferentes ? "/" + String(d.getFullYear()).slice(2) : ""), titulo: nomeMes(d) }; });
    indice = (d) => (d.getFullYear() - inicio.getFullYear()) * 12 + d.getMonth() - inicio.getMonth();
  } else {
    baldes = Array.from({ length: fim.getFullYear() - inicio.getFullYear() + 1 }, (_, i) => ({ rotulo: String(inicio.getFullYear() + i), titulo: String(inicio.getFullYear() + i) }));
    indice = (d) => d.getFullYear() - inicio.getFullYear();
  }
  const somas = baldes.map(() => 0);
  lista.forEach((t, k) => {
    const i = indice(datas[k]);
    if (i >= 0 && i < somas.length) somas[i] += t.tipo === "income" ? t.valor : -t.valor;
  });
  let acumulado = 0;
  return baldes.map((b, i) => { acumulado += somas[i]; return { ...b, valor: Math.round(acumulado * 100) / 100 }; });
}
/* periodo pode ser um número de dias, "tudo", "intervalo" (datas De/Até) ou um mês: "mes:2026-12". */
function mesDoPeriodo(periodo) {
  const m = /^mes:(\d{4})-(\d{2})$/.exec(periodo || "");
  return m ? { chave: m[1] + "-" + m[2], ano: Number(m[1]), mes: Number(m[2]) } : null;
}
const FILTRO_DATA_CLS = "w-full bg-[#0D1917] border border-[#1E3D36] rounded-lg px-2.5 py-2 text-sm outline-none";
function todayISOde(d) { return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"); }
/* filtroInicial (opcional) chega quando se vem de outra tela, ex.: clicar em "Saídas" na Visão geral
   abre aqui com { tipo: "expense", periodo: "mes:2026-12" }. */
function TransacoesScreen({ contas, cartoes, categorias, transacoes, onAddTransacao, onUpdateTransacao, onDeleteTransacao, filtroInicial }) {
  const fi = filtroInicial || {};
  const [periodo, setPeriodo] = useState(fi.periodo || "30");
  const [fOrigem, setFOrigem] = useState(fi.origem || "todas");
  const [fTipo, setFTipo] = useState(fi.tipo || "todas");
  const [fCategoria, setFCategoria] = useState(fi.categoria || "todas");
  const [intervalo, setIntervalo] = useState({ de: fi.de || "", ate: fi.ate || "" });
  const intervaloInvertido = periodo === "intervalo" && intervalo.de && intervalo.ate && intervalo.de > intervalo.ate;
  const mesAtual = "mes:" + chaveMes(new Date());
  const mesFiltro = mesDoPeriodo(periodo);
  const [modal, setModal] = useState(null);
  const cats = catMap(categorias);
  const originName = (t) => { const list = t.origemTipo === "conta" ? contas : cartoes; const item = list.find((x) => x.id === t.origemId); return item ? item.nome : "—"; };
  const filtered = useMemo(() => {
    const cutoff = new Date(); cutoff.setHours(0, 0, 0, 0); cutoff.setDate(cutoff.getDate() - Number(periodo));
    return transacoes.filter((t) => {
      const d = new Date(t.data + "T00:00:00");
      if (mesFiltro) { if (t.data.slice(0, 7) !== mesFiltro.chave) return false; }
      else if (periodo === "intervalo") {
        if (intervalo.de && t.data < intervalo.de) return false;
        if (intervalo.ate && t.data > intervalo.ate) return false;
      }
      else if (periodo !== "tudo" && d < cutoff) return false;
      if (fOrigem !== "todas" && t.origemTipo + ":" + t.origemId !== fOrigem) return false;
      if (fTipo !== "todas" && t.tipo !== fTipo) return false;
      if (fCategoria !== "todas" && t.categoria !== fCategoria) return false;
      return true;
    }).sort((a, b) => b.data.localeCompare(a.data) || b.id - a.id);
  }, [transacoes, periodo, intervalo, fOrigem, fTipo, fCategoria]);
  const graficos = useMemo(() => {
    const entradas = filtered.filter((t) => t.tipo === "income").reduce((s, t) => s + t.valor, 0);
    const saidas = filtered.filter((t) => t.tipo === "expense").reduce((s, t) => s + t.valor, 0);
    // mostra as categorias de saída; se o filtro só tem entradas, mostra as de entrada
    const tipoCat = fTipo === "income" || (saidas === 0 && entradas > 0) ? "income" : "expense";
    const doTipo = filtered.filter((t) => t.tipo === tipoCat);
    // ao passar o mouse numa categoria aparecem as maiores transações dela; "Ver mais" filtra a lista abaixo
    const porCategoria = somarPorCategoria(doTipo, cats).map((it) => {
      const lista = doTipo.filter((t) => it.chaves.includes(t.categoria));
      return { ...it, detalhes: maioresTransacoes(lista, 4, it.cor), restantes: Math.max(0, lista.length - 4),
               onVerMais: it.chave && fCategoria !== it.chave ? () => { setFTipo(tipoCat); setFCategoria(it.chave); } : undefined };
    });
    return { entradas, saidas, tipoCat, pontos: resultadoAcumulado(filtered, periodo, intervalo), categorias: porCategoria };
  }, [filtered, periodo, intervalo, fTipo, fCategoria, categorias]);
  return (
    <div className="flex flex-col gap-5">
      <div className="rounded-2xl border border-[#1E3D36] bg-[#12241F] p-4 flex flex-wrap items-center gap-2">
        <select aria-label="Período" value={periodo} onChange={(e) => setPeriodo(e.target.value)} className="bg-[#0D1917] border border-[#1E3D36] rounded-lg px-2.5 py-2 text-sm outline-none">
          <option value="7">Últimos 7 dias</option><option value="15">Últimos 15 dias</option><option value="30">Últimos 30 dias</option><option value="60">Últimos 60 dias</option><option value="90">Últimos 90 dias</option><option value="365">Último ano</option><option value="tudo">Todo o período</option><option value="intervalo">Escolher datas…</option>
          <option value={mesAtual}>Este mês ({monthLabel()})</option>
          {mesFiltro && periodo !== mesAtual && <option value={periodo}>{nomeMes(new Date(mesFiltro.ano, mesFiltro.mes - 1, 1))}</option>}
        </select>
        {periodo === "intervalo" && (
          <div className="flex items-center gap-2 text-sm text-[#F1E9D8]/60" aria-label="Intervalo de datas">
            <span>De</span>
            <div className="w-40"><CampoData valor={intervalo.de} onChange={(de) => setIntervalo((v) => ({ ...v, de }))} className={FILTRO_DATA_CLS} /></div>
            <span>até</span>
            <div className="w-40"><CampoData valor={intervalo.ate} onChange={(ate) => setIntervalo((v) => ({ ...v, ate }))} className={FILTRO_DATA_CLS} /></div>
            {intervaloInvertido && <span role="alert" className="text-[#E0847F] text-xs">A data inicial é depois da final.</span>}
          </div>
        )}
        <select aria-label="Origem" value={fOrigem} onChange={(e) => setFOrigem(e.target.value)} className="bg-[#0D1917] border border-[#1E3D36] rounded-lg px-2.5 py-2 text-sm outline-none">
          <option value="todas">Todas as origens</option>
          <optgroup label="Contas">{contas.map((c) => <option key={"c" + c.id} value={"conta:" + c.id}>{c.nome}</option>)}</optgroup>
          <optgroup label="Cartões">{cartoes.map((c) => <option key={"k" + c.id} value={"cartao:" + c.id}>{c.nome}</option>)}</optgroup>
        </select>
        <select aria-label="Tipo" value={fTipo} onChange={(e) => setFTipo(e.target.value)} className="bg-[#0D1917] border border-[#1E3D36] rounded-lg px-2.5 py-2 text-sm outline-none">
          <option value="todas">Entradas e saídas</option><option value="income">Entradas</option><option value="expense">Saídas</option>
        </select>
        <select aria-label="Categoria" value={fCategoria} onChange={(e) => setFCategoria(e.target.value)} className="bg-[#0D1917] border border-[#1E3D36] rounded-lg px-2.5 py-2 text-sm outline-none">
          <option value="todas">Todas as categorias</option>
          {Object.entries(cats).map(([k, c]) => <option key={k} value={k}>{c.label}</option>)}
        </select>
        <button onClick={() => setModal("new")} className="ml-auto inline-flex items-center gap-2 rounded-xl bg-[#D4AF6A] text-[#0D1917] font-semibold text-sm px-4 py-2.5 hover:brightness-110 transition">
          <Icon name="plus" className="w-4 h-4" strokeWidth={2.2} /> Nova transação
        </button>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-4">
        <Painel titulo="Resultado acumulado" className="lg:col-span-3"
                subtitulo={filtered.length ? "Entradas menos saídas no filtro: +" + formatMoney(graficos.entradas) + " / -" + formatMoney(graficos.saidas) : "Segue os filtros acima"}>
          <GraficoLinha pontos={graficos.pontos} nomeSerie="Resultado acumulado" titulo="Resultado acumulado no período filtrado" vazio="Nenhuma transação com esses filtros." />
        </Painel>
        <Painel titulo={graficos.tipoCat === "income" ? "Entradas por categoria" : "Saídas por categoria"} subtitulo="Dentro dos filtros acima" className="lg:col-span-2">
          <BarrasHorizontais itens={graficos.categorias} titulo="Valores por categoria no filtro" vazio="Nada para somar com esses filtros." />
        </Painel>
      </div>
      <div className="rounded-2xl border border-[#1E3D36] bg-[#12241F] p-2 divide-y divide-[#1E3D36]/60 max-h-[560px] overflow-y-auto">
        {filtered.map((t) => {
          const cat = cats[t.categoria] || { label: t.categoria, color: "#9AA5A3" };
          const positive = t.tipo === "income";
          return (
            <div key={t.id} data-data={t.data} className="flex items-center gap-3 px-3 py-3 hover:bg-white/[0.02] transition">
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 min-w-0"><span className="text-sm truncate">{t.titulo}</span>{t.sincronizada && <SeloBanco />}</div>
                <div className="flex items-center gap-2 mt-1 flex-wrap text-xs text-[#F1E9D8]/60">
                  <span className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-full" style={{ background: cat.color }} />{cat.label}</span>
                  <span>· {formatDate(t.data)}</span><span>· {originName(t)}</span>
                </div>
              </div>
              <div className="text-sm font-semibold tabular-nums shrink-0" style={{ color: positive ? "#7FBFA0" : "#E0847F" }}>{positive ? "+" : "-"}{formatMoney(t.valor)}</div>
              <button onClick={() => setModal(t)} aria-label="Editar transação" className="text-[#F1E9D8]/60 hover:text-[#D4AF6A] transition p-1"><Icon name="pencil" className="w-4 h-4" /></button>
              <DeleteButton onConfirm={() => onDeleteTransacao(t)} />
            </div>
          );
        })}
        {filtered.length === 0 && <div className="p-5 text-sm text-[#F1E9D8]/60">Nenhuma transação com esses filtros.{transacoes.length > 0 && periodo !== "tudo" ? " Escolha \"Todo o período\" para ver as mais antigas." : ""}</div>}
      </div>
      {modal && <TransactionModal initial={modal === "new" ? null : modal} contas={contas} cartoes={cartoes} categorias={categorias} onClose={() => setModal(null)}
        onSave={async (data) => { const ok = modal === "new" ? await onAddTransacao(data) : await onUpdateTransacao(modal, data); if (ok) setModal(null); }} />}
    </div>
  );
}
