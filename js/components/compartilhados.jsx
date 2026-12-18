/* ================= componentes compartilhados ================= */
const INPUT_CLS = "w-full bg-[#0D1917] border border-[#1E3D36] rounded-lg px-3 py-2.5 text-sm outline-none focus:border-[#D4AF6A]/60";
function Field({ label, children }) {
  return <div className="mb-4"><label className="block text-xs text-[#F1E9D8]/50 mb-1.5">{label}</label>{children}</div>;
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
    <button onClick={() => setArmed(true)} aria-label="Excluir" className="text-[#F1E9D8]/40 hover:text-[#E0847F] transition p-1 shrink-0"><Icon name="trash" className="w-4 h-4" /></button>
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
          <button onClick={onClose} aria-label="Fechar" className="text-[#F1E9D8]/45 hover:text-[#F1E9D8] transition"><Icon name="x" className="w-5 h-5" /></button>
        </div>
        {children}
      </div>
    </div>
  );
}
function OrigemSelect({ value, onChange, contas, cartoes, allowCartao }) {
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)} className={INPUT_CLS}>
      <optgroup label="Contas">{contas.map((c) => <option key={"c" + c.id} value={"conta:" + c.id}>{c.nome}</option>)}</optgroup>
      {allowCartao && <optgroup label="Cartões">{cartoes.map((c) => <option key={"k" + c.id} value={"cartao:" + c.id}>{c.nome}</option>)}</optgroup>}
    </select>
  );
}
