/* ================= tela de entrar =================
   Só aparece quando a API roda com MODO=demo (docker compose): ela pede login e
   responde 401. Três caminhos: entrar, criar conta ou entrar como visitante (dados
   de exemplo por 24 horas, sem cadastro). No uso pessoal e na demo do navegador
   esta tela nunca aparece. */
function TelaEntrar({ aviso, onEntrou }) {
  const [modo, setModo] = useState("entrar"); // "entrar" | "cadastro"
  const [email, setEmail] = useState("");
  const [senha, setSenha] = useState("");
  const [erro, setErro] = useState("");
  const [enviando, setEnviando] = useState(""); // "" | "conta" | "visitante"

  const tentar = async (tipo, acao) => {
    if (enviando) return;
    setErro("");
    setEnviando(tipo);
    try { await acao(); await onEntrou(); }
    catch (e) { setErro(e.message); }
    finally { setEnviando(""); }
  };
  const enviar = (ev) => {
    ev.preventDefault();
    tentar("conta", () => (modo === "entrar" ? api.auth.entrar(email, senha) : api.auth.cadastrar(email, senha)));
  };
  const abaCls = (ativa) => "flex-1 py-2 rounded-lg text-sm font-medium transition-colors " +
    (ativa ? "bg-[#D4AF6A]/15 text-[#D4AF6A]" : "text-[#F1E9D8]/60 hover:text-[#F1E9D8]/80");

  return (
    <div className="min-h-screen flex items-center justify-center px-5 py-10">
      <div className="w-full max-w-sm">
        <div className="flex items-center justify-center gap-2.5 mb-6">
          <div className="w-10 h-10 rounded-full bg-[#D4AF6A] text-[#0D1917] flex items-center justify-center"><Icon name="wallet" className="w-5 h-5" strokeWidth={2} /></div>
          <div className="text-xl font-semibold">Meu Dinheiro</div>
        </div>
        <div className="rounded-2xl border border-[#1E3D36] bg-[#12241F] p-5 space-y-4">
          {aviso && <div className="text-sm text-[#F1E9D8]/70 text-center">{aviso}</div>}
          <div className="flex gap-1 rounded-xl bg-[#0D1917] p-1" role="tablist">
            <button type="button" role="tab" aria-selected={modo === "entrar"} className={abaCls(modo === "entrar")} onClick={() => { setModo("entrar"); setErro(""); }}>Entrar</button>
            <button type="button" role="tab" aria-selected={modo === "cadastro"} className={abaCls(modo === "cadastro")} onClick={() => { setModo("cadastro"); setErro(""); }}>Criar conta</button>
          </div>
          <form onSubmit={enviar} className="space-y-3">
            <div>
              <label htmlFor="entrar-email" className="block text-xs text-[#F1E9D8]/60 mb-1.5">Email</label>
              <input id="entrar-email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} className={INPUT_CLS} />
            </div>
            <div>
              <label htmlFor="entrar-senha" className="block text-xs text-[#F1E9D8]/60 mb-1.5">Senha</label>
              <input id="entrar-senha" type="password" autoComplete={modo === "entrar" ? "current-password" : "new-password"} required
                     minLength={modo === "cadastro" ? 8 : undefined} value={senha} onChange={(e) => setSenha(e.target.value)} className={INPUT_CLS} />
            </div>
            {modo === "cadastro" && <div className="text-xs text-[#F1E9D8]/60">Pelo menos 8 caracteres. Sua conta começa vazia, com o orçamento montado.</div>}
            {erro && <div role="alert" className="text-sm text-[#E0847F]">{erro}</div>}
            <button type="submit" disabled={!!enviando}
                    className="w-full rounded-xl bg-[#D4AF6A] text-[#0D1917] font-semibold py-2.5 text-sm hover:brightness-110 disabled:opacity-60">
              {enviando === "conta" ? "Aguarde…" : modo === "entrar" ? "Entrar" : "Criar conta e entrar"}
            </button>
          </form>
          <div className="flex items-center gap-3 text-xs text-[#F1E9D8]/60"><div className="flex-1 h-px bg-[#1E3D36]" />ou<div className="flex-1 h-px bg-[#1E3D36]" /></div>
          <button type="button" disabled={!!enviando} onClick={() => tentar("visitante", () => api.auth.visitante())}
                  className="w-full rounded-xl border border-[#D4AF6A]/50 text-[#D4AF6A] font-semibold py-2.5 text-sm hover:bg-[#D4AF6A]/10 disabled:opacity-60">
            {enviando === "visitante" ? "Preparando os dados de exemplo…" : "Entrar como visitante"}
          </button>
          <div className="text-xs text-center text-[#F1E9D8]/60">Sem cadastro: você recebe dados fictícios, que são apagados depois de 24 horas.</div>
        </div>
      </div>
    </div>
  );
}

/* Faixa no topo para quem entrou pela API em MODO=demo: diz quem está usando e tem o botão de sair. */
function FaixaSessao({ sessao, onSair }) {
  const visitante = sessao.usuario && sessao.usuario.visitante;
  const expira = sessao.expiraEm ? new Date(sessao.expiraEm) : null;
  const quando = expira && !isNaN(expira) ? expira.toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "";
  return (
    <div className="mb-5 rounded-xl border border-[#1E3D36] bg-white/[0.02] px-4 py-2.5 flex flex-wrap items-center gap-x-3 gap-y-2 text-xs">
      <span className="rounded-md bg-[#1E3D36] text-[#F1E9D8]/80 font-bold uppercase tracking-wide px-1.5 py-0.5 text-[10px]">{visitante ? "Visitante" : "Conta"}</span>
      <span className="flex-1 min-w-[220px] text-[#F1E9D8]/70">
        {visitante ? `Você entrou como visitante, com dados fictícios. Eles são apagados em ${quando}.` : `Conectado como ${sessao.usuario && sessao.usuario.email}.`}
      </span>
      <button onClick={onSair} className="font-semibold text-[#D4AF6A] hover:underline">Sair</button>
    </div>
  );
}
