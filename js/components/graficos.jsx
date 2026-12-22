/* ================= gráficos =================
   Gráficos pequenos feitos à mão em HTML e SVG, sem biblioteca extra.
   Todos entram crescendo do zero quando a tela abre e mudam com transição
   suave quando os dados mudam. Cada um traz uma tabela escondida para leitores de tela. */
/* As cores dos gráficos passaram no validador de daltonismo contra o fundo #12241F.
   São um pouco mais fortes que o verde e o vermelho dos textos, que se confundiam
   para quem não distingue verde de vermelho. */
const COR_ENTRADA = "#3DAA80";
const COR_SAIDA = "#E8705A";
const CORES_PRIORIDADE = { Alta: "#E05A5A", "Média": "#C79520", Baixa: "#4F9BE8" };
const COR_OURO = "#D4AF6A";
const COR_NEUTRA = "#9AA5A3";
const COR_TRILHO = "#0D1917";
// cores para séries sem cor própria (ex.: um cartão por série), sempre nesta ordem
const CORES_SERIE = ["#338CED", "#E76624", "#00A888", "#D28E05"];
const MESES_CURTOS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
const SUAVE = "cubic-bezier(.22,1,.36,1)";

/* ---------- dados ---------- */
function chaveMes(d) { return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0"); }
function nomeMes(d) { const s = d.toLocaleDateString("pt-BR", { month: "long", year: "numeric" }); return s.charAt(0).toUpperCase() + s.slice(1); }
/* Os últimos n meses, do mais antigo ao atual: [{ chave: "2026-12", rotulo: "dez", titulo: "Dezembro de 2026" }] */
function ultimosMeses(n) {
  const hoje = new Date();
  const lista = [];
  for (let i = n - 1; i >= 0; i--) {
    const d = new Date(hoje.getFullYear(), hoje.getMonth() - i, 1);
    lista.push({ chave: chaveMes(d), rotulo: MESES_CURTOS[d.getMonth()], titulo: nomeMes(d) });
  }
  return lista;
}
/* Soma, para cada mês da lista, os itens cuja data cai nele. */
function somarPorMes(itens, meses, dataDe, valorDe) {
  const idx = {};
  meses.forEach((m, i) => { idx[m.chave] = i; });
  const somas = meses.map(() => 0);
  itens.forEach((it) => {
    const d = dataDe(it);
    if (!d) return;
    const i = idx[String(d).slice(0, 7)];
    if (i !== undefined) somas[i] += Number(valorDe(it)) || 0;
  });
  return somas;
}
/* Entradas e saídas dos últimos 6 meses, no formato do GraficoColunas. */
function fluxoMensal(transacoes, filtro) {
  const meses = ultimosMeses(6);
  const lista = filtro ? transacoes.filter(filtro) : transacoes;
  const ent = somarPorMes(lista.filter((t) => t.tipo === "income"), meses, (t) => t.data, (t) => t.valor);
  const sai = somarPorMes(lista.filter((t) => t.tipo === "expense"), meses, (t) => t.data, (t) => t.valor);
  return meses.map((m, i) => ({ chave: m.chave, rotulo: m.rotulo, titulo: m.titulo, valores: [ent[i], sai[i]] }));
}
/* As n transações de maior valor da lista, no formato das dicas: [{ nome: "Padaria", valor: 13.4, cor }]. */
function maioresTransacoes(lista, n = 4, cor) {
  return [...lista].sort((a, b) => b.valor - a.valor).slice(0, n)
    .map((t) => ({ nome: t.titulo, valor: t.valor, cor: cor || (t.tipo === "income" ? COR_ENTRADA : COR_SAIDA) }));
}
const SERIES_FLUXO = [{ nome: "Entradas", cor: COR_ENTRADA }, { nome: "Saídas", cor: COR_SAIDA }];
/* Soma por categoria, das maiores para as menores. Depois de `limite` itens, o resto vira "Outras". */
function somarPorCategoria(transacoes, cats, limite = 5) {
  const totais = {};
  transacoes.forEach((t) => { totais[t.categoria] = (totais[t.categoria] || 0) + t.valor; });
  const itens = Object.entries(totais).filter(([, v]) => v > 0).sort((a, b) => b[1] - a[1])
    .map(([k, v]) => ({ chave: k, chaves: [k], rotulo: (cats[k] || {}).label || k, valor: v, cor: (cats[k] || {}).color || COR_NEUTRA }));
  if (itens.length <= limite) return itens;
  const sobra = itens.slice(limite - 1);
  const resto = sobra.reduce((s, i) => s + i.valor, 0);
  return [...itens.slice(0, limite - 1), { chave: null, chaves: sobra.map((i) => i.chave), rotulo: "Outras", valor: resto, cor: COR_NEUTRA }];
}

/* ---------- escala e formatos ---------- */
/* Divisões "redondas" para o eixo: 0, 500, 1.000, 1.500... */
function escalaBonita(minimo, maximo, partes = 4) {
  minimo = Math.min(0, minimo); maximo = Math.max(0, maximo);
  const faixa = maximo - minimo || 1;
  const bruto = faixa / partes;
  const pot = Math.pow(10, Math.floor(Math.log10(bruto)));
  const passo = [1, 2, 2.5, 5, 10].map((m) => m * pot).find((p) => p >= bruto) || 10 * pot;
  const min = Math.floor(minimo / passo) * passo;
  const max = Math.ceil(maximo / passo) * passo || passo;
  const marcas = [];
  for (let v = min; v <= max + passo / 2; v += passo) marcas.push(Math.round(v * 100) / 100);
  return { min, max, marcas };
}
function formatEixo(v) {
  const a = Math.abs(v);
  const sinal = v < 0 ? "-" : "";
  if (a >= 1e6) return sinal + (a / 1e6).toLocaleString("pt-BR", { maximumFractionDigits: 1 }) + " mi";
  if (a >= 1e3) return sinal + (a / 1e3).toLocaleString("pt-BR", { maximumFractionDigits: 1 }) + " mil";
  return sinal + a.toLocaleString("pt-BR", { maximumFractionDigits: 0 });
}
function formatPct(v) { return (Number.isFinite(v) ? Math.round(v) : 0) + "%"; }

/* ---------- peças comuns ---------- */
/* Fica true um quadro depois de montar: é o que faz as barras crescerem a partir do zero. */
function useMontado() {
  const [montado, setMontado] = useState(false);
  useEffect(() => {
    let id2;
    const id1 = requestAnimationFrame(() => { id2 = requestAnimationFrame(() => setMontado(true)); });
    return () => { cancelAnimationFrame(id1); cancelAnimationFrame(id2); };
  }, []);
  return montado;
}
function Painel({ titulo, subtitulo, children, className = "" }) {
  return (
    <div className={"rounded-2xl border border-[#1E3D36] bg-[#12241F] p-5 flex flex-col min-w-0 " + className}>
      <div className="mb-4">
        <div className="text-sm font-semibold">{titulo}</div>
        {subtitulo && <div className="text-xs text-[#F1E9D8]/60 mt-0.5">{subtitulo}</div>}
      </div>
      <div className="flex-1 flex flex-col justify-center min-w-0">{children}</div>
    </div>
  );
}
function SemDados({ texto }) {
  return <div className="min-h-[120px] flex items-center justify-center text-center text-xs text-[#F1E9D8]/60 px-4">{texto || "Ainda não há dados para este gráfico."}</div>;
}
function Legenda({ series }) {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 mt-3 text-xs text-[#F1E9D8]/60">
      {series.map((s, i) => <span key={i} className="flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-sm" style={{ background: s.cor }} />{s.nome}</span>)}
    </div>
  );
}
/* A tabela fica dentro de um div sr-only: uma <table> não respeita a largura de 1px do
   sr-only e, no celular, uma tabela larga fazia a página inteira rolar para o lado. */
function TabelaOculta({ titulo, cabecalho, linhas }) {
  return (
    <div className="sr-only">
      <table>
        <caption>{titulo}</caption>
        <thead><tr>{cabecalho.map((c) => <th key={c} scope="col">{c}</th>)}</tr></thead>
        <tbody>{linhas.map((l, i) => <tr key={i}>{l.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}
/* Caixinha que aparece ao passar o mouse (ou tocar) num ponto do gráfico. */
/* dica.detalhes (opcional): as maiores transações daquele ponto, ex.: "Padaria R$ 13,40".
   dica.onVerMais (opcional): mostra o botão "Ver mais", que leva à tela com tudo. */
function Dica({ dica }) {
  if (!dica) return null;
  const interativa = !!dica.onVerMais;
  return (
    <div className={(interativa ? "" : "pointer-events-none ") + "absolute z-20 rounded-lg border border-[#1E3D36] bg-[#0D1917]/95 px-3 py-2 text-xs shadow-lg whitespace-nowrap"}
         style={{ left: dica.x, top: dica.y, transform: "translate(-50%, calc(-100% - 10px))", animation: "dicaIn .15s ease" }}>
      <div className="font-semibold mb-1 text-[#F1E9D8]">{dica.titulo}</div>
      {dica.linhas.map((l, i) => (
        <div key={i} className="flex items-center gap-2 text-[#F1E9D8]/75">
          {l.cor && <span className="w-2 h-2 rounded-sm shrink-0" style={{ background: l.cor }} />}
          <span className="flex-1">{l.nome}</span><span className="tabular-nums font-medium text-[#F1E9D8] ml-3">{l.valor}</span>
        </div>
      ))}
      <ListaDetalhes detalhes={dica.detalhes} />
      {interativa && <BotaoVerMais onClick={dica.onVerMais} />}
    </div>
  );
}
/* Lista curta de transações dentro de uma dica: nome à esquerda, valor à direita. */
function ListaDetalhes({ detalhes }) {
  if (!detalhes || !detalhes.length) return null;
  return (
    <div className="mt-1.5 pt-1.5 border-t border-[#1E3D36] flex flex-col gap-0.5 max-w-[260px]">
      {detalhes.map((d, i) => (
        <div key={i} className="flex items-center gap-2 text-[#F1E9D8]/65">
          {d.cor && <span className="w-1.5 h-1.5 rounded-full shrink-0" style={{ background: d.cor }} />}
          <span className="flex-1 min-w-0 truncate">{d.nome}</span><span className="tabular-nums text-[#F1E9D8]/90 ml-3 shrink-0">{formatMoney(d.valor)}</span>
        </div>
      ))}
    </div>
  );
}
function BotaoVerMais({ onClick, texto = "Ver mais" }) {
  return (
    <button type="button" onClick={(e) => { e.stopPropagation(); onClick(); }}
            className="mt-2 w-full inline-flex items-center justify-center gap-1 rounded-md bg-[#D4AF6A]/15 text-[#D4AF6A] font-semibold px-2 py-1 hover:bg-[#D4AF6A]/25 transition">
      {texto} <Icon name="chevronRight" className="w-3 h-3" strokeWidth={2.2} />
    </button>
  );
}
/* No celular a dica abre com um toque e fecha com um toque fora do gráfico.
   O navegador às vezes manda um "mouse saiu" logo depois do toque; esse é ignorado. */
function useSaidaDoGrafico(caixa, aberta, fechar) {
  const ultimoToque = useRef(0);
  useEffect(() => {
    if (!aberta) return;
    const fora = (e) => { if (caixa.current && !caixa.current.contains(e.target)) fechar(); };
    document.addEventListener("pointerdown", fora);
    return () => document.removeEventListener("pointerdown", fora);
  }, [aberta]);
  return {
    onPointerDown: (e) => { if (e.pointerType !== "mouse") ultimoToque.current = Date.now(); },
    onMouseLeave: () => { if (Date.now() - ultimoToque.current > 800) fechar(); },
  };
}
/* Posição da dica dentro da caixa do gráfico, sem deixar sair pelas bordas. */
function posicaoDica(caixa, clientX, yTopo) {
  const r = caixa.getBoundingClientRect();
  const x = Math.max(80, Math.min(r.width - 80, clientX - r.left));
  return { x, y: yTopo };
}
function EixoY({ escala, altura }) {
  const faixa = escala.max - escala.min;
  return (
    <div className="relative w-11 shrink-0" style={{ height: altura }} aria-hidden="true">
      {escala.marcas.map((m) => (
        <div key={m} className="absolute right-0 text-[10px] leading-none text-[#F1E9D8]/60 tabular-nums" style={{ bottom: ((m - escala.min) / faixa) * 100 + "%", transform: "translateY(50%)" }}>{formatEixo(m)}</div>
      ))}
    </div>
  );
}
function Grade({ escala }) {
  const faixa = escala.max - escala.min;
  return escala.marcas.map((m) => (
    <div key={m} className={"absolute inset-x-0 border-t " + (m === 0 ? "border-[#F1E9D8]/20" : "border-[#1E3D36]")} style={{ bottom: ((m - escala.min) / faixa) * 100 + "%" }} />
  ));
}

/* ---------- colunas (uma ou mais séries por grupo) ----------
   grupos: [{ rotulo, titulo, valores: [n, ...], detalhes?, onVerMais? }]   series: [{ nome, cor }]
   detalhes e onVerMais aparecem na dica do grupo (veja Dica).
   referencia (opcional): { valor, nome } vira uma linha tracejada, ex.: o teto do orçamento. */
function GraficoColunas({ grupos, series, altura = 150, referencia, formatar = formatMoney, vazio, titulo = "Gráfico" }) {
  const montado = useMontado();
  const caixa = useRef(null);
  const [dica, setDica] = useState(null);
  const saida = useSaidaDoGrafico(caixa, !!dica, () => setDica(null));
  const todos = grupos.flatMap((g) => g.valores);
  const maior = Math.max(0, ...todos, referencia ? referencia.valor : 0);
  if (!grupos.length || !(Math.max(0, ...todos) > 0)) return <SemDados texto={vazio} />;
  const escala = escalaBonita(0, maior);
  const pct = (v) => (Math.max(0, v) / escala.max) * 100;
  const mostrar = (e, g) => {
    if (!caixa.current) return;
    const topo = (1 - Math.max(...g.valores) / escala.max) * altura;
    const linhas = series.map((s, j) => ({ nome: s.nome, cor: s.cor, valor: formatar(g.valores[j]) }));
    if (referencia) linhas.push({ nome: referencia.nome, valor: formatar(referencia.valor) });
    setDica({ ...posicaoDica(caixa.current, e.clientX, Math.max(28, topo)), titulo: g.titulo || g.rotulo, linhas, detalhes: g.detalhes, onVerMais: g.onVerMais });
  };
  return (
    <div className="min-w-0">
      <div className="flex gap-2">
        <EixoY escala={escala} altura={altura} />
        <div ref={caixa} className="relative flex-1 min-w-0" style={{ height: altura }} {...saida} role="img" aria-label={titulo}>
          <Grade escala={escala} />
          {referencia && referencia.valor > 0 && (
            <div className="absolute inset-x-0 border-t-[1.5px] border-dashed border-[#F1E9D8]/50 z-[1] pointer-events-none" style={{ bottom: pct(referencia.valor) + "%" }}>
              <span className="absolute right-0 -top-4 text-[10px] text-[#F1E9D8]/60 bg-[#12241F] px-1 tabular-nums">{referencia.nome} {formatEixo(referencia.valor)}</span>
            </div>
          )}
          <div className="absolute inset-0 flex items-end">
            {grupos.map((g, i) => (
              <div key={i} className="h-full flex-1 flex items-end justify-center gap-[2px] px-1 cursor-default"
                   onMouseMove={(e) => mostrar(e, g)} onClick={(e) => mostrar(e, g)}>
                {g.valores.map((v, j) => (
                  <div key={j} className="flex-1 max-w-[18px]" style={{
                    height: montado ? pct(v) + "%" : "0%", minHeight: montado && v > 0 ? 2 : 0,
                    background: series[j].cor, borderRadius: "4px 4px 0 0",
                    transition: `height .8s ${SUAVE} ${i * 55 + j * 25}ms`,
                  }} />
                ))}
              </div>
            ))}
          </div>
          <Dica dica={dica} />
        </div>
      </div>
      <div className="flex gap-2 mt-1.5" aria-hidden="true">
        <div className="w-11 shrink-0" />
        <div className="flex-1 flex">{grupos.map((g, i) => <div key={i} className="flex-1 text-center text-[10px] text-[#F1E9D8]/60 truncate">{g.rotulo}</div>)}</div>
      </div>
      {series.length > 1 && <Legenda series={series} />}
      <TabelaOculta titulo={titulo} cabecalho={["", ...series.map((s) => s.nome)]} linhas={grupos.map((g) => [g.titulo || g.rotulo, ...g.valores.map((v) => formatar(v))])} />
    </div>
  );
}

/* ---------- linha com área (aceita valores negativos) ----------
   pontos: [{ rotulo, titulo, valor }] */
function GraficoLinha({ pontos, cor = COR_OURO, altura = 150, formatar = formatMoney, vazio, titulo = "Gráfico", nomeSerie = "Valor" }) {
  const montado = useMontado();
  const caixa = useRef(null);
  const [ativo, setAtivo] = useState(null);
  const saida = useSaidaDoGrafico(caixa, ativo !== null, () => setAtivo(null));
  const valores = pontos.map((p) => p.valor);
  if (pontos.length < 2 || valores.every((v) => v === 0)) return <SemDados texto={vazio} />;
  const escala = escalaBonita(Math.min(...valores), Math.max(...valores));
  const faixa = escala.max - escala.min;
  const n = pontos.length;
  const px = (i) => (i / (n - 1)) * 100;
  const py = (v) => ((escala.max - v) / faixa) * 100;
  const linha = pontos.map((p, i) => (i ? "L" : "M") + px(i).toFixed(2) + " " + py(p.valor).toFixed(2)).join(" ");
  const area = linha + ` L 100 ${py(0).toFixed(2)} L 0 ${py(0).toFixed(2)} Z`;
  const passoRotulo = Math.max(1, Math.ceil(n / 6));
  const mover = (e) => {
    const r = caixa.current.getBoundingClientRect();
    setAtivo(Math.max(0, Math.min(n - 1, Math.round(((e.clientX - r.left) / r.width) * (n - 1)))));
  };
  const p = ativo !== null ? pontos[ativo] : null;
  const ultimo = pontos[n - 1];
  return (
    <div className="min-w-0">
      <div className="flex gap-2">
        <EixoY escala={escala} altura={altura} />
        <div ref={caixa} className="relative flex-1 min-w-0 cursor-crosshair" style={{ height: altura }} onMouseMove={mover} onClick={mover} {...saida} role="img" aria-label={titulo}>
          <Grade escala={escala} />
          <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 w-full h-full overflow-visible"
               style={{ clipPath: montado ? "inset(-10% -2% -10% -2%)" : "inset(-10% 102% -10% -2%)", transition: `clip-path 1s ${SUAVE}` }}>
            <path d={area} fill={cor} fillOpacity="0.1" stroke="none" />
            <path d={linha} fill="none" stroke={cor} strokeWidth="2" vectorEffect="non-scaling-stroke" strokeLinejoin="round" strokeLinecap="round" />
          </svg>
          {/* ponto final, sempre visível */}
          <div className="absolute w-2.5 h-2.5 rounded-full pointer-events-none" style={{ left: "100%", top: py(ultimo.valor) + "%", transform: "translate(-50%,-50%)", background: cor, boxShadow: "0 0 0 2px #12241F", opacity: montado ? 1 : 0, transition: "opacity .3s ease .9s" }} />
          {p && <>
            <div className="absolute inset-y-0 border-l border-[#F1E9D8]/25 pointer-events-none" style={{ left: px(ativo) + "%" }} />
            <div className="absolute w-2.5 h-2.5 rounded-full pointer-events-none" style={{ left: px(ativo) + "%", top: py(p.valor) + "%", transform: "translate(-50%,-50%)", background: cor, boxShadow: "0 0 0 2px #12241F" }} />
            <Dica dica={{ x: Math.max(80, Math.min((caixa.current ? caixa.current.offsetWidth : 300) - 80, (px(ativo) / 100) * (caixa.current ? caixa.current.offsetWidth : 300))), y: Math.max(28, (py(p.valor) / 100) * altura), titulo: p.titulo || p.rotulo, linhas: [{ nome: nomeSerie, cor, valor: formatar(p.valor) }] }} />
          </>}
        </div>
      </div>
      <div className="flex gap-2 mt-1.5" aria-hidden="true">
        <div className="w-11 shrink-0" />
        <div className="relative flex-1 h-3">
          {pontos.map((pt, i) => (i % passoRotulo === 0 || i === n - 1) && (i === n - 1 || n - 1 - i >= passoRotulo / 2) && (
            <span key={i} className="absolute text-[10px] text-[#F1E9D8]/60 whitespace-nowrap" style={{ left: px(i) + "%", transform: i === 0 ? "none" : i === n - 1 ? "translateX(-100%)" : "translateX(-50%)" }}>{pt.rotulo}</span>
          ))}
        </div>
      </div>
      <TabelaOculta titulo={titulo} cabecalho={["", nomeSerie]} linhas={pontos.map((pt) => [pt.titulo || pt.rotulo, formatar(pt.valor)])} />
    </div>
  );
}

/* ---------- barras horizontais com o valor escrito ----------
   itens: [{ rotulo, valor, cor, detalhe, detalhes?, onVerMais? }]. Valor negativo usa o tamanho absoluto.
   Com detalhes, passar o mouse (ou tocar) numa barra abre uma dica com essas transações
   e, com onVerMais, o botão "Ver mais". */
function BarrasHorizontais({ itens, formatar = formatMoney, vazio, titulo = "Gráfico" }) {
  const montado = useMontado();
  const caixa = useRef(null);
  const [ativo, setAtivo] = useState(null);
  const saida = useSaidaDoGrafico(caixa, ativo !== null, () => setAtivo(null));
  itens = itens.filter((i) => Number.isFinite(i.valor));
  const maior = Math.max(0, ...itens.map((i) => Math.abs(i.valor)));
  if (!itens.length || !(maior > 0)) return <SemDados texto={vazio} />;
  return (
    <div ref={caixa} className="flex flex-col gap-3" role="img" aria-label={titulo} {...saida}>
      {itens.map((it, i) => (
        <div key={it.rotulo + i} className={"relative min-w-0" + (it.detalhes ? " cursor-pointer" : "")}
             onMouseEnter={it.detalhes ? () => setAtivo(i) : undefined} onMouseLeave={it.detalhes ? () => setAtivo(null) : undefined}
             onClick={it.detalhes ? () => setAtivo(i) : undefined}>
          <div className="flex items-center justify-between text-xs mb-1.5 gap-3">
            <span className="flex items-center gap-1.5 min-w-0 text-[#F1E9D8]/75"><span className="w-2 h-2 rounded-full shrink-0" style={{ background: it.cor }} /><span className="truncate">{it.rotulo}</span></span>
            <span className="tabular-nums font-medium shrink-0">{formatar(it.valor)}{it.detalhe && <span className="text-[#F1E9D8]/60 font-normal"> · {it.detalhe}</span>}</span>
          </div>
          <div className="h-2 rounded-full overflow-hidden" style={{ background: COR_TRILHO }}>
            <div className="h-full" style={{ width: montado ? Math.max(1, (Math.abs(it.valor) / maior) * 100) + "%" : "0%", background: it.cor, borderRadius: "0 4px 4px 0", transition: `width .8s ${SUAVE} ${i * 70}ms`, filter: ativo === i ? "brightness(1.2)" : undefined }} />
          </div>
          {ativo === i && it.detalhes && (
            /* o pt-1.5 é uma "ponte" invisível: o mouse desce da barra até a dica sem fechá-la */
            <div className="absolute left-0 top-full z-20 pt-1.5" style={{ animation: "dicaIn .15s ease" }}>
              <div className="rounded-lg border border-[#1E3D36] bg-[#0D1917]/95 px-3 py-2 text-xs shadow-lg min-w-[200px]">
                <div className="font-semibold text-[#F1E9D8] flex justify-between gap-3"><span>{it.rotulo}</span><span className="tabular-nums">{formatar(it.valor)}</span></div>
                <ListaDetalhes detalhes={it.detalhes} />
                {it.restantes > 0 && <div className="text-[#F1E9D8]/60 mt-1">+ {it.restantes} {it.restantes === 1 ? "outra" : "outras"}</div>}
                {it.onVerMais && <BotaoVerMais onClick={it.onVerMais} />}
              </div>
            </div>
          )}
        </div>
      ))}
      <TabelaOculta titulo={titulo} cabecalho={["Item", "Valor"]} linhas={itens.map((it) => [it.rotulo, formatar(it.valor)])} />
    </div>
  );
}

/* ---------- uma barra dividida em partes de um todo ----------
   segmentos: [{ rotulo, valor, cor }] */
function BarraSegmentada({ segmentos, formatar = formatMoney, vazio, titulo = "Gráfico" }) {
  const montado = useMontado();
  const [ativo, setAtivo] = useState(null);
  const total = segmentos.filter((s) => s.valor > 0).reduce((s, x) => s + x.valor, 0);
  if (!(total > 0)) return <SemDados texto={vazio} />;
  return (
    <div className="min-w-0">
      <div className="flex h-3.5 gap-[2px] rounded-full overflow-hidden" role="img" aria-label={titulo} onMouseLeave={() => setAtivo(null)}>
        {segmentos.map((s, i) => s.valor > 0 && (
          <div key={i} onMouseEnter={() => setAtivo(i)} onClick={() => setAtivo(i)} className="h-full shrink"
               style={{ width: montado ? (s.valor / total) * 100 + "%" : "0%", minWidth: montado ? 3 : 0, background: s.cor, opacity: ativo !== null && ativo !== i ? 0.45 : 1, transition: `width .9s ${SUAVE} ${i * 80}ms, opacity .2s ease` }} />
        ))}
      </div>
      <div className={"grid grid-cols-1 gap-x-5 gap-y-2 mt-4" + (segmentos.length > 3 ? " sm:grid-cols-2" : "")}>
        {segmentos.map((s, i) => (
          <div key={i} className="flex items-center gap-2 text-xs" onMouseEnter={() => setAtivo(i)} onMouseLeave={() => setAtivo(null)}>
            {/* destaque pelo marcador e pelo nome (o texto nunca fica apagado: contraste mínimo de 4,5:1) */}
            <span className="w-2.5 h-2.5 rounded-sm shrink-0 transition-opacity" style={{ background: s.cor, opacity: ativo !== null && ativo !== i ? 0.45 : 1 }} />
            <span className={"flex-1 min-w-0 truncate " + (ativo === i ? "text-[#F1E9D8]" : "text-[#F1E9D8]/70")}>{s.rotulo}</span>
            <span className="tabular-nums font-medium">{formatar(Math.max(0, s.valor))}</span>
            <span className="tabular-nums text-[#F1E9D8]/60 w-9 text-right">{formatPct((Math.max(0, s.valor) / total) * 100)}</span>
          </div>
        ))}
      </div>
      <TabelaOculta titulo={titulo} cabecalho={["Parte", "Valor", "%"]} linhas={segmentos.map((s) => [s.rotulo, formatar(s.valor), formatPct((Math.max(0, s.valor) / total) * 100)])} />
    </div>
  );
}

/* ---------- anel de progresso (um número só) ---------- */
function AnelProgresso({ pct, cor = COR_OURO, tamanho = 116, espessura = 10, centro, sub }) {
  const montado = useMontado();
  const r = (tamanho - espessura) / 2;
  const c = 2 * Math.PI * r;
  const p = Math.max(0, Math.min(100, Number.isFinite(pct) ? pct : 0));
  return (
    <div className="relative shrink-0" style={{ width: tamanho, height: tamanho }}>
      <svg width={tamanho} height={tamanho} viewBox={`0 0 ${tamanho} ${tamanho}`} aria-hidden="true">
        <circle cx={tamanho / 2} cy={tamanho / 2} r={r} fill="none" stroke={COR_TRILHO} strokeWidth={espessura} />
        {p > 0 && <circle cx={tamanho / 2} cy={tamanho / 2} r={r} fill="none" stroke={cor} strokeWidth={espessura} strokeLinecap="round"
                          strokeDasharray={c} strokeDashoffset={montado ? c * (1 - p / 100) : c}
                          transform={`rotate(-90 ${tamanho / 2} ${tamanho / 2})`} style={{ transition: `stroke-dashoffset 1.1s ${SUAVE}, stroke .3s ease` }} />}
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
        <div className="text-xl font-semibold tabular-nums leading-tight">{centro}</div>
        {sub && <div className="text-[10px] text-[#F1E9D8]/60 mt-0.5 px-3 leading-tight">{sub}</div>}
      </div>
    </div>
  );
}
/* Anel ao lado de uma lista curta de números. */
function ResumoAnel({ pct, cor, centro, sub, linhas }) {
  return (
    <div className="flex flex-col sm:flex-row items-center gap-5">
      <AnelProgresso pct={pct} cor={cor} centro={centro} sub={sub} />
      <div className="flex-1 w-full flex flex-col gap-2.5">
        {linhas.map((l) => (
          <div key={l.nome} className="flex items-center justify-between gap-3 text-xs">
            <span className="flex items-center gap-1.5 text-[#F1E9D8]/60">{l.cor && <span className="w-2 h-2 rounded-full shrink-0" style={{ background: l.cor }} />}{l.nome}</span>
            <span className="tabular-nums font-medium" style={l.destaque ? { color: l.destaque } : undefined}>{l.valor}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
