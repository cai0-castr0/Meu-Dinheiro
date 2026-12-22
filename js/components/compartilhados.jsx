/* ================= componentes compartilhados ================= */
const INPUT_CLS = "w-full bg-[#0D1917] border border-[#1E3D36] rounded-lg px-3 py-2.5 text-sm outline-none focus:border-[#D4AF6A]/60";
function Field({ label, children }) {
  return <div className="mb-4"><label className="block text-xs text-[#F1E9D8]/60 mb-1.5">{label}</label>{children}</div>;
}
function ProgressBar({ pct, color }) {
  const w = Math.max(0, Math.min(100, pct || 0));
  return (
    <div className="h-2 rounded-full bg-[#0D1917] overflow-hidden">
      <div className="h-full rounded-full transition-all duration-500" style={{ width: w + "%", background: color }} />
    </div>
  );
}
/* Envia uma ação uma vez só: enquanto a primeira não termina, cliques repetidos são ignorados. */
function useEnvio() {
  const [enviando, setEnviando] = useState(false);
  const emAndamento = useRef(false);
  const enviar = async (fn) => {
    if (emAndamento.current) return;
    emAndamento.current = true; setEnviando(true);
    try { await fn(); } finally { emAndamento.current = false; setEnviando(false); }
  };
  return [enviando, enviar];
}
function DeleteButton({ onConfirm }) {
  const [armed, setArmed] = useState(false);
  const [enviando, enviar] = useEnvio();
  useEffect(() => { if (!armed) return; const t = setTimeout(() => setArmed(false), 3000); return () => clearTimeout(t); }, [armed]);
  return armed || enviando ? (
    <button disabled={enviando} onClick={() => enviar(async () => { await onConfirm(); setArmed(false); })} className="text-xs font-semibold text-[#E0847F] px-2 py-1 rounded-lg bg-[#E0847F]/15 shrink-0 disabled:opacity-50">{enviando ? "Excluindo…" : "Confirmar"}</button>
  ) : (
    <button onClick={() => setArmed(true)} aria-label="Excluir" className="text-[#F1E9D8]/60 hover:text-[#E0847F] transition p-1 shrink-0"><Icon name="trash" className="w-4 h-4" /></button>
  );
}
/* Aviso no canto da tela. message = { texto, erro }: erro mostra o ícone e a cor de alerta. */
function Toast({ message }) {
  if (!message || !message.texto) return null;
  return (
    <div role={message.erro ? "alert" : "status"} className={"fixed bottom-6 right-6 z-[70] flex items-center gap-2 rounded-xl border bg-[#12241F] px-4 py-3 max-w-sm " + (message.erro ? "border-[#E0847F]/50" : "border-[#1E3D36]")} style={{ animation: "toastIn 0.25s ease" }}>
      <span className={message.erro ? "text-[#E0847F]" : "text-[#D4AF6A]"}><Icon name={message.erro ? "x" : "check"} className="w-4 h-4" /></span>
      <span className="text-sm text-[#F1E9D8]/90">{message.texto}</span>
    </div>
  );
}
/* Botões Cancelar / Salvar dos formulários. Salvar fica desligado enquanto grava. */
function BotoesModal({ onClose, onSalvar, enviando }) {
  return (
    <div className="flex items-center gap-2 mt-2">
      <button onClick={onClose} className="flex-1 rounded-xl py-2.5 text-sm font-medium border border-[#1E3D36] text-[#F1E9D8]/70">Cancelar</button>
      <button onClick={onSalvar} disabled={enviando} className="flex-1 rounded-xl py-2.5 text-sm font-semibold bg-[#D4AF6A] text-[#0D1917] hover:brightness-110 transition disabled:opacity-60">{enviando ? "Salvando…" : "Salvar"}</button>
    </div>
  );
}
/* Se uma tela quebrar, mostra o erro só nela em vez de deixar o painel inteiro em branco. */
class ErrorBoundary extends React.Component {
  constructor(props) { super(props); this.state = { erro: null }; }
  static getDerivedStateFromError(erro) { return { erro }; }
  componentDidCatch(erro) { console.error("Erro na tela:", erro); }
  componentDidUpdate(prev) { if (prev.chave !== this.props.chave && this.state.erro) this.setState({ erro: null }); }
  render() {
    if (!this.state.erro) return this.props.children;
    return (
      <div className="rounded-2xl border border-[#E0847F]/40 bg-[#12241F] p-6 text-sm space-y-2">
        <div className="font-semibold text-[#E0847F]">Esta tela encontrou um erro e não pôde ser mostrada.</div>
        <div className="text-[#F1E9D8]/60">{String(this.state.erro.message || this.state.erro)}</div>
        <button onClick={() => this.setState({ erro: null })} className="rounded-lg px-3 py-1.5 border border-[#1E3D36] text-[#F1E9D8]/80">Tentar de novo</button>
      </div>
    );
  }
}
function ModalShell({ title, onClose, children }) {
  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center p-4 bg-black/60" onClick={onClose}>
      <div onClick={(e) => e.stopPropagation()} style={{ animation: "modalIn 0.2s ease" }}
           className="w-full max-w-md rounded-2xl border border-[#1E3D36] bg-[#12241F] p-6 max-h-[90vh] overflow-y-auto" role="dialog" aria-modal="true">
        <div className="flex items-center justify-between mb-5">
          <div className="text-base font-semibold">{title}</div>
          <button onClick={onClose} aria-label="Fechar" className="text-[#F1E9D8]/60 hover:text-[#F1E9D8] transition"><Icon name="x" className="w-5 h-5" /></button>
        </div>
        {children}
      </div>
    </div>
  );
}
/* Selo "banco": marca o que veio da sincronização com o banco (Pluggy). */
function SeloBanco({ titulo = "Veio da sincronização com o banco" }) {
  return <span title={titulo} className="inline-flex items-center gap-1 rounded-md bg-[#6FC2C6]/12 text-[#6FC2C6] px-1.5 py-px text-[10px] font-medium uppercase tracking-wide shrink-0"><Icon name="sync" className="w-2.5 h-2.5" strokeWidth={2.4} />banco</span>;
}
function OrigemSelect({ value, onChange, contas, cartoes, allowCartao }) {
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)} className={INPUT_CLS}>
      <optgroup label="Contas">{contas.map((c) => <option key={"c" + c.id} value={"conta:" + c.id}>{c.nome}</option>)}</optgroup>
      {allowCartao && <optgroup label="Cartões">{cartoes.map((c) => <option key={"k" + c.id} value={"cartao:" + c.id}>{c.nome}</option>)}</optgroup>}
    </select>
  );
}
/* Campo de dinheiro. Aceita "13,40" ou "13.40" (o campo numérico do navegador recusava a vírgula).
   As setinhas, e as teclas ↑ e ↓, somam ou tiram R$ 1,00 (passo), mantendo os centavos.
   valor é o texto do campo; onChange recebe o texto novo. Converta com parseValor() ao salvar. */
function CampoValor({ valor, onChange, passo = 1, negativo = false, className = INPUT_CLS, compacto = false, ...resto }) {
  const limpar = (t) => {
    let s = t.replace(negativo ? /[^\d.,-]/g : /[^\d.,]/g, "");
    if (negativo) s = s.replace(/(?!^)-/g, "");
    return s;
  };
  const somar = (delta) => {
    const atual = parseValor(valor);
    let novo = (Number.isFinite(atual) ? atual : 0) + delta;
    if (!negativo) novo = Math.max(0, novo);
    onChange(valorParaCampo(Math.round(novo * 100) / 100));
  };
  const teclas = (e) => {
    if (e.key === "ArrowUp") { e.preventDefault(); somar(passo); }
    else if (e.key === "ArrowDown") { e.preventDefault(); somar(-passo); }
    if (resto.onKeyDown) resto.onKeyDown(e);
  };
  const seta = "flex-1 flex items-center justify-center text-[#F1E9D8]/60 hover:text-[#D4AF6A] hover:bg-white/[0.04] transition";
  return (
    <div className="relative">
      <input {...resto} type="text" inputMode="decimal" autoComplete="off" value={valor ?? ""} onChange={(e) => onChange(limpar(e.target.value))} onKeyDown={teclas}
             className={className + (compacto ? " pr-6" : " pr-9")} />
      {!resto.disabled && (
        <div className={"absolute inset-y-[3px] right-[3px] flex flex-col rounded-md overflow-hidden " + (compacto ? "w-4" : "w-6")}>
          <button type="button" tabIndex={-1} onClick={() => somar(passo)} aria-label="Somar R$ 1" title="+ R$ 1,00" className={seta}>
            <svg viewBox="0 0 10 6" className="w-2.5 h-1.5" fill="currentColor"><path d="M5 0 10 6H0Z" /></svg>
          </button>
          <button type="button" tabIndex={-1} onClick={() => somar(-passo)} aria-label="Tirar R$ 1" title="- R$ 1,00" className={seta}>
            <svg viewBox="0 0 10 6" className="w-2.5 h-1.5" fill="currentColor"><path d="M0 0h10L5 6Z" /></svg>
          </button>
        </div>
      )}
    </div>
  );
}
/* Campo de data sempre em DD/MM/AAAA, seja qual for o idioma do navegador
   (o campo de data nativo seguia o idioma do Chrome e aparecia MM/DD/AAAA).
   As barras entram sozinhas enquanto se digita. O botão do calendário abre o seletor do navegador.
   valor e onChange usam AAAA-MM-DD, como o banco; data incompleta ou inválida vira "". */
function CampoData({ valor, onChange, className = INPUT_CLS }) {
  const [texto, setTexto] = useState(isoParaBR(valor));
  const seletor = useRef(null);
  useEffect(() => { if ((valor || "") !== brParaISO(texto)) setTexto(isoParaBR(valor)); }, [valor]);
  const digitar = (bruto) => {
    const n = bruto.replace(/\D/g, "").slice(0, 8);
    const t = n.length > 4 ? n.slice(0, 2) + "/" + n.slice(2, 4) + "/" + n.slice(4) : n.length > 2 ? n.slice(0, 2) + "/" + n.slice(2) : n;
    setTexto(t);
    onChange(brParaISO(t));
  };
  const abrirCalendario = () => {
    const el = seletor.current;
    if (!el) return;
    try { el.showPicker(); } catch (e) { el.focus(); el.click(); }
  };
  const invalida = texto.length === 10 && !brParaISO(texto);
  return (
    <div className="relative">
      <input type="text" inputMode="numeric" placeholder="DD/MM/AAAA" value={texto} onChange={(e) => digitar(e.target.value)} maxLength={10}
             className={className + " pr-9 tabular-nums" + (invalida ? " border-[#E0847F]/60" : "")} aria-invalid={invalida || undefined} />
      <button type="button" onClick={abrirCalendario} aria-label="Abrir calendário" className="absolute right-1.5 top-1/2 -translate-y-1/2 p-1.5 text-[#F1E9D8]/60 hover:text-[#D4AF6A] transition">
        <Icon name="calendar" className="w-4 h-4" />
      </button>
      <input ref={seletor} type="date" tabIndex={-1} aria-hidden="true" value={valor || ""} onChange={(e) => { setTexto(isoParaBR(e.target.value)); onChange(e.target.value); }}
             className="absolute right-0 bottom-0 w-px h-px opacity-0 pointer-events-none" />
    </div>
  );
}
/* Aviso do modo demonstração, no topo de todas as telas. */
function FaixaDemo({ onRestaurar }) {
  const [enviando, enviar] = useEnvio();
  return (
    <div className="mb-5 rounded-xl border border-[#D4AF6A]/30 bg-[#D4AF6A]/[0.07] px-4 py-2.5 flex flex-wrap items-center gap-x-3 gap-y-2 text-xs">
      <span className="rounded-md bg-[#D4AF6A] text-[#0D1917] font-bold uppercase tracking-wide px-1.5 py-0.5 text-[10px]">Demo</span>
      <span className="flex-1 min-w-[220px] text-[#F1E9D8]/75">Demonstração com dados fictícios. Pode mexer à vontade: o que você muda fica só neste navegador.</span>
      <button onClick={() => enviar(onRestaurar)} disabled={enviando} className="font-semibold text-[#D4AF6A] hover:underline disabled:opacity-50">{enviando ? "Restaurando…" : "Restaurar dados de exemplo"}</button>
    </div>
  );
}
