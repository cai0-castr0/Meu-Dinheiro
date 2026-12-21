"""Login do MODO=demo: contas com email e senha, visitantes temporários e tokens JWT.

- Senha: argon2id (argon2-cffi), nunca guardada em texto. Email ou senha errados dão a
  mesma mensagem (e o mesmo tempo), para não revelar quais emails têm conta.
- Token: JWT HS256 assinado com JWT_SEGREDO (só no .env), com `sub` (id do usuário) e
  `exp`. Quem tem conta recebe um token de JWT_MINUTOS; o visitante, um que vale até ele
  expirar (VISITANTE_HORAS). Cada pedido confere a assinatura, a validade e se o usuário
  ainda existe: visitante apagado pela limpeza perde o acesso na hora.
- Visitante: usuário sem email, com os dados de exemplo, que expira em 24 horas.
  limpar_visitantes() apaga os vencidos e, por ON DELETE CASCADE, tudo o que eles criaram.
"""
import re
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import delete, func, select

from . import dados_demo
from .config import Config
from .modelos import Usuario
from .servicos import ErroDeNegocio

ALGORITMO = "HS256"
SENHA_MINIMA, SENHA_MAXIMA = 8, 128
EMAIL = re.compile(r"[^@\s]{1,64}@[^@\s.]+(\.[^@\s.]+)+")
_hasher = PasswordHasher()
_HASH_FALSO = _hasher.hash("senha-que-ninguem-usa")  # para email inexistente gastar o mesmo tempo


def agora():
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)  # UTC, sem fuso (como fica no banco)


class NaoAutenticado(ErroDeNegocio):
    def __init__(self, mensagem):
        super().__init__(mensagem, 401)


# ------------------------------------------------------------------- tokens
def emitir_token(config: Config, usuario: Usuario, momento=None):
    momento = momento or agora()
    expira = usuario.expira_em if usuario.visitante else momento + timedelta(minutes=config.jwt_minutos)
    dados = {"sub": str(usuario.id), "vis": bool(usuario.visitante),
             "iat": int(momento.replace(tzinfo=timezone.utc).timestamp()),
             "exp": int(expira.replace(tzinfo=timezone.utc).timestamp())}
    return {"token": jwt.encode(dados, config.jwt_segredo, algorithm=ALGORITMO),
            "expiraEm": expira.isoformat() + "Z", "usuario": descrever(usuario)}


def descrever(usuario: Usuario):
    return {"email": usuario.email, "visitante": bool(usuario.visitante),
            "expiraEm": usuario.expira_em.isoformat() + "Z" if usuario.expira_em else None}


def ler_token(config: Config, token: str):
    """Id do usuário do token, ou NaoAutenticado (vencido, assinatura errada, malformado)."""
    try:
        dados = jwt.decode(token, config.jwt_segredo, algorithms=[ALGORITMO], options={"require": ["exp", "sub"]})
        return int(dados["sub"])
    except jwt.ExpiredSignatureError:
        raise NaoAutenticado("Sua sessão expirou. Entre de novo.") from None
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise NaoAutenticado("Sessão inválida. Entre de novo.") from None


def usuario_do_token(s, config: Config, token: str):
    usuario = s.get(Usuario, ler_token(config, token))
    if usuario is None or usuario.senha_hash is None and not usuario.visitante:
        raise NaoAutenticado("Sessão inválida. Entre de novo.")  # apagado, ou o usuário local (que não entra por aqui)
    if usuario.visitante and usuario.expira_em <= agora():
        raise NaoAutenticado("O acesso de visitante acabou (dura 24 horas). Entre como visitante de novo.")
    return usuario


# ------------------------------------------------------------- contas e senha
def _ler_credenciais(dados):
    if not isinstance(dados, dict):
        raise ErroDeNegocio("O corpo do pedido precisa ser um objeto JSON.")
    email, senha = dados.get("email"), dados.get("senha")
    if not isinstance(email, str) or not EMAIL.fullmatch(email.strip()) or len(email.strip()) > 254:
        raise ErroDeNegocio("Informe um email válido.")
    if not isinstance(senha, str) or not senha:
        raise ErroDeNegocio("Informe a senha.")
    return email.strip().lower(), senha


def cadastrar(s, config: Config, dados):
    email, senha = _ler_credenciais(dados)
    if not SENHA_MINIMA <= len(senha) <= SENHA_MAXIMA:
        raise ErroDeNegocio(f"A senha precisa ter de {SENHA_MINIMA} a {SENHA_MAXIMA} caracteres.")
    if s.scalar(select(Usuario.id).where(Usuario.email == email)) is not None:
        raise ErroDeNegocio("Esse email já tem conta. Use Entrar.", 409)
    usuario = Usuario(email=email, senha_hash=_hasher.hash(senha), visitante=False, criado_em=agora())
    s.add(usuario)
    s.flush()
    dados_demo.categorias_padrao(s, usuario.id)  # começa sem contas, mas com o orçamento montado
    from .servicos import gravar_config
    s.info["usuario_id"] = usuario.id
    gravar_config(s, "migrado_localstorage", "nada")
    return emitir_token(config, usuario)


def entrar(s, config: Config, dados):
    email, senha = _ler_credenciais(dados)
    usuario = s.scalar(select(Usuario).where(Usuario.email == email))
    try:
        _hasher.verify(usuario.senha_hash if usuario and usuario.senha_hash else _HASH_FALSO, senha)
        if usuario is None:
            raise VerificationError()
    except (VerificationError, InvalidHashError):
        raise NaoAutenticado("Email ou senha incorretos.") from None
    if _hasher.check_needs_rehash(usuario.senha_hash):
        usuario.senha_hash = _hasher.hash(senha)
    return emitir_token(config, usuario)


# ------------------------------------------------------------------ visitantes
def entrar_como_visitante(s, config: Config, momento=None):
    momento = momento or agora()
    limpar_visitantes(s, momento)
    ativos = s.scalar(select(func.count()).select_from(Usuario).where(Usuario.visitante.is_(True)))
    if ativos >= config.limite_visitantes:
        raise ErroDeNegocio("Muitos visitantes agora. Tente de novo mais tarde ou use a demo do navegador.", 503)
    usuario = Usuario(email=None, senha_hash=None, visitante=True, criado_em=momento,
                      expira_em=momento + timedelta(hours=config.visitante_horas))
    s.add(usuario)
    s.flush()
    dados_demo.copiar_para(s, usuario.id, datetime.now().date())
    return emitir_token(config, usuario, momento)


def limpar_visitantes(s, momento=None):
    """Apaga visitantes vencidos; o banco apaga os dados deles junto (ON DELETE CASCADE)."""
    momento = momento or agora()
    return s.execute(delete(Usuario).where(Usuario.visitante.is_(True), Usuario.expira_em <= momento)).rowcount
