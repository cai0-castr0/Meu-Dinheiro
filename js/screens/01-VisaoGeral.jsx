/* ================= Tela 1: Visão geral ================= */
/* Bloco de número no topo. Com onClick vira botão e leva à tela responsável. */
function StatCard({ label, value, icon, color, valueColor, onClick, dica }) {
  color = color || "#D4AF6A";
  return (
    <button type="button" onClick={onClick} title={dica}
            className="group relative text-left rounded-2xl border border-[#1E3D36] bg-[#12241F] p-5 flex items-center gap-3 transition hover:border-[#D4AF6A]/45 hover:bg-[#152A24]">
      <div className="w-10 h-10 rounded-full flex items-center justify-center shrink-0" style={{ background: color + "22", color }}><Icon name={icon} className="w-5 h-5" /></div>
      <div className="min-w-0 flex-1"><div className="text-xs text-[#F1E9D8]/60 truncate">{label}</div><div className="text-lg font-semibold tabular-nums" style={valueColor ? { color: valueColor } : undefined}>{value}</div></div>
      <Icon name="chevronRight" className="absolute top-3 right-3 w-3.5 h-3.5 text-[#F1E9D8]/20 group-hover:text-[#D4AF6A] transition" />
    </button>
  );
}
/* navegar(tela, filtro): troca de tela; o filtro (opcional) já abre a tela de Transações filtrada.
   filtro = { tipo, periodo, categoria, origem } — veja TransacoesScreen. */
function OverviewScreen({ contas, cartoes, categorias, transacoes, navegar }) {
  const saldoGeral = contas.reduce((s, c) => s + c.saldo, 0);
  const faturaCartoes = cartoes.reduce((s, c) => s + c.limiteUsado, 0);
  const entradasMes = useMemo(() => transacoes.filter((t) => t.tipo === "income" && isCurrentMonth(t.data)).reduce((s, t) => s + t.valor, 0), [transacoes]);
  const saidasMes = useMemo(() => transacoes.filter((t) => t.tipo === "expense" && isCurrentMonth(t.data)).reduce((s, t) => s + t.valor, 0), [transacoes]);
  const mesAtual = "mes:" + chaveMes(new Date());
  // cada mês do gráfico mostra, ao passar o mouse, as maiores entradas e saídas dele
  const fluxo = useMemo(() => fluxoMensal(transacoes).map((g) => {
    const doMes = transacoes.filter((t) => t.data.slice(0, 7) === g.chave);
    return {
      ...g,
      detalhes: [...maioresTransacoes(doMes.filter((t) => t.tipo === "income"), 3), ...maioresTransacoes(doMes.filter((t) => t.tipo === "expense"), 3)],
      onVerMais: doMes.length ? () => navegar("transacoes", { periodo: "mes:" + g.chave }) : undefined,
    };
  }), [transacoes]);
  // gastos por categoria do mês atual; se o mês ainda não tem saídas, usa o último mês que teve
  const gastosCategoria = useMemo(() => {
    const saidas = transacoes.filter((t) => t.tipo === "expense");
    const hoje = chaveMes(new Date());
    let mes = hoje;
    if (!saidas.some((t) => t.data.slice(0, 7) === hoje)) {
      const anteriores = saidas.map((t) => t.data.slice(0, 7)).filter((m) => m < hoje).sort();
      if (anteriores.length) mes = anteriores[anteriores.length - 1];
    }
    const [a, m] = mes.split("-").map(Number);
    const doMes = saidas.filter((t) => t.data.slice(0, 7) === mes);
    const itens = somarPorCategoria(doMes, catMap(categorias)).map((it) => {
      const lista = doMes.filter((t) => it.chaves.includes(t.categoria));
      return {
        ...it,
        detalhes: maioresTransacoes(lista, 4, it.cor),
        restantes: Math.max(0, lista.length - 4),
        onVerMais: () => navegar("transacoes", { tipo: "expense", periodo: "mes:" + mes, categoria: it.chave || "todas" }),
      };
    });
    return { titulo: nomeMes(new Date(a, m - 1, 1)), atual: mes === hoje, itens };
  }, [transacoes, categorias]);
  return (
    <div className="flex flex-col gap-5">
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <StatCard label="Saldo geral consolidado" value={formatMoney(saldoGeral)} icon="wallet" color={saldoGeral < 0 ? "#E0847F" : undefined} valueColor={saldoGeral < 0 ? "#E0847F" : undefined}
                  onClick={() => navegar("contas")} dica="Ver contas bancárias" />
        <StatCard label="Fatura atual dos cartões" value={formatMoney(faturaCartoes)} icon="card" color="#E0847F"
                  onClick={() => navegar("cartoes")} dica="Ver cartões de crédito" />
        <StatCard label={"Entradas — " + monthLabel()} value={formatMoney(entradasMes)} icon="up" color="#7FBFA0"
                  onClick={() => navegar("transacoes", { tipo: "income", periodo: mesAtual })} dica="Ver as entradas deste mês" />
        <StatCard label={"Saídas — " + monthLabel()} value={formatMoney(saidasMes)} icon="down" color="#E0847F"
                  onClick={() => navegar("transacoes", { tipo: "expense", periodo: mesAtual })} dica="Ver as saídas deste mês" />
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-4">
        <Painel titulo="Entradas e saídas" subtitulo="Últimos 6 meses · passe o mouse num mês para ver as maiores transações" className="lg:col-span-3">
          <GraficoColunas grupos={fluxo} series={SERIES_FLUXO} titulo="Entradas e saídas dos últimos 6 meses" vazio="Nenhuma transação nos últimos 6 meses." />
        </Painel>
        <Painel titulo="Para onde foi o dinheiro" subtitulo={"Saídas por categoria — " + gastosCategoria.titulo + (gastosCategoria.atual ? "" : " (último mês com saídas)")} className="lg:col-span-2">
          <BarrasHorizontais itens={gastosCategoria.itens} titulo="Saídas por categoria" vazio="Nenhuma saída lançada ainda." />
        </Painel>
      </div>
    </div>
  );
}
