"""Validação das entradas com Pydantic (itens 3, 4, 9, 10, 17, 18 do relatório).

Os campos têm o mesmo nome do JSON que o front-end manda (camelCase), para as
mensagens de erro citarem o campo como a pessoa o vê. Cada regra devolve uma
mensagem em português; main.py transforma o primeiro erro em {"erro": "..."} (400).

Aceita o que a v1 aceitava: valor como número ou texto com vírgula ("13,40"),
inteiro como número ou texto. Recusa: booleanos no lugar de números, NaN, Infinity,
valores acima de R$ 1 bilhão, datas fora de AAAA-MM-DD ou fora de 1900–2100 e textos
com mais de 120 caracteres.
"""
import math
import re
from datetime import date
from typing import Annotated, Any, Literal, Optional

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, ValidationInfo
from pydantic_core import PydanticCustomError

from .dinheiro import brl, para_centavos

VALOR_MAXIMO = 1_000_000_000
TAMANHO_TEXTO = 120
ANO_MINIMO, ANO_MAXIMO = 1900, 2100
PRIORIDADES = ("Alta", "Média", "Baixa")
_FORMATO_DATA = re.compile(r"\d{4}-\d{2}-\d{2}")


def erro(mensagem):
    return PydanticCustomError("negocio", mensagem)


# ----------------------------------------------------------- tipos de campo
def _texto(obrigatorio=True, maximo=TAMANHO_TEXTO):
    def validar(valor, info: ValidationInfo):
        campo = info.field_name
        if valor is not None and (isinstance(valor, bool) or not isinstance(valor, (str, int, float))):
            raise erro(f"O campo '{campo}' precisa ser um texto.")
        valor = "" if valor is None else str(valor).strip()
        if obrigatorio and not valor:
            raise erro(f"O campo '{campo}' é obrigatório.")
        if len(valor) > maximo:
            raise erro(f"O campo '{campo}' pode ter no máximo {maximo} caracteres.")
        return valor or None
    return BeforeValidator(validar)


def _dinheiro(obrigatorio=True, minimo=None):
    """Devolve CENTAVOS (int)."""
    def validar(valor, info: ValidationInfo):
        campo = info.field_name
        if valor is None or (isinstance(valor, str) and not valor.strip()):
            if obrigatorio:
                raise erro(f"O campo '{campo}' é obrigatório.")
            return None
        if isinstance(valor, bool) or not isinstance(valor, (str, int, float)):
            raise erro(f"O campo '{campo}' precisa ser um número.")
        try:
            numero = float(str(valor).strip().replace(",", "."))
        except ValueError:
            raise erro(f"O campo '{campo}' precisa ser um número.") from None
        if not math.isfinite(numero):
            raise erro(f"O campo '{campo}' precisa ser um número.")
        if abs(numero) > VALOR_MAXIMO:
            raise erro(f"O campo '{campo}' passa do máximo permitido ({brl(VALOR_MAXIMO * 100)}).")
        centavos = para_centavos(round(numero, 2))
        if minimo is not None and centavos < minimo:
            raise erro(f"O campo '{campo}' precisa ser no mínimo {brl(minimo)}.")
        return centavos
    return BeforeValidator(validar)


def _inteiro(padrao=None):
    def validar(valor, info: ValidationInfo):
        campo = info.field_name
        if valor is None or valor == "":
            return padrao
        if isinstance(valor, bool):
            raise erro(f"O campo '{campo}' precisa ser um número inteiro.")
        if isinstance(valor, float) and valor.is_integer():
            valor = int(valor)
        if isinstance(valor, str) and re.fullmatch(r"-?\d{1,15}", valor.strip()):
            valor = int(valor)
        if not isinstance(valor, int) or abs(valor) >= 10 ** 15:
            raise erro(f"O campo '{campo}' precisa ser um número inteiro.")
        return valor
    return BeforeValidator(validar)


def _data(obrigatorio=True):
    def validar(valor, info: ValidationInfo):
        campo = info.field_name
        if isinstance(valor, date):
            return valor
        texto = _texto(obrigatorio=obrigatorio).func(valor, info)
        if texto is None:
            return None
        try:
            if not _FORMATO_DATA.fullmatch(texto):
                raise ValueError
            d = date.fromisoformat(texto)
        except ValueError:
            raise erro(f"Data inválida em '{campo}' (use AAAA-MM-DD).") from None
        if not ANO_MINIMO <= d.year <= ANO_MAXIMO:
            raise erro(f"A data em '{campo}' precisa estar entre {ANO_MINIMO} e {ANO_MAXIMO}.")
        return d
    return BeforeValidator(validar)


def _prioridade(valor):
    p = valor or "Média"
    if p not in PRIORIDADES:
        raise erro("Prioridade inválida.")
    return p


def _booleano(valor):
    return bool(valor)


Texto = Annotated[Optional[str], _texto(), Field(default=None, validate_default=True)]
TextoOpcional = Annotated[Optional[str], _texto(obrigatorio=False), Field(default=None, validate_default=True)]
Centavos = Annotated[Optional[int], _dinheiro(), Field(default=None, validate_default=True)]
CentavosPositivos = Annotated[Optional[int], _dinheiro(minimo=1), Field(default=None, validate_default=True)]
CentavosNaoNegativos = Annotated[Optional[int], _dinheiro(minimo=0), Field(default=None, validate_default=True)]
CentavosOpcionais = Annotated[Optional[int], _dinheiro(obrigatorio=False, minimo=0), Field(default=None)]
Data = Annotated[Optional[date], _data(), Field(default=None, validate_default=True)]
DataOpcional = Annotated[Optional[date], _data(obrigatorio=False), Field(default=None)]
Prioridade = Annotated[str, BeforeValidator(_prioridade), Field(default="Média", validate_default=True)]
Booleano = Annotated[bool, BeforeValidator(_booleano), Field(default=False)]


def Inteiro(padrao=None):  # noqa: N802 (é um tipo)
    return Annotated[Optional[int], _inteiro(padrao), Field(default=padrao, validate_default=True)]


class Entrada(BaseModel):
    """Campos a mais no JSON são ignorados (o front manda o objeto inteiro de volta)."""
    model_config = ConfigDict(extra="ignore")


# ------------------------------------------------------------------ entradas
class ContaEntrada(Entrada):
    """Ao criar, `saldo` (ou `saldoInicial`) é o saldo inicial. Ao editar, `saldoInicial`
    muda o inicial (as transações continuam valendo) e `saldo` acerta o saldo atual."""
    nome: Texto
    saldo: Annotated[Optional[int], _dinheiro(obrigatorio=False), Field(default=None)]
    saldoInicial: Annotated[Optional[int], _dinheiro(obrigatorio=False), Field(default=None)]


class CartaoEntrada(Entrada):
    nome: Texto
    limiteTotal: CentavosPositivos
    limiteUsado: CentavosOpcionais
    fechamento: Inteiro(10)
    vencimento: Inteiro(20)


class PagamentoEntrada(Entrada):
    """Sem `data`, vale a de hoje."""
    valor: CentavosPositivos
    contaId: Inteiro()
    data: DataOpcional


class LimiteCategoriaEntrada(Entrada):
    limiteMensal: CentavosNaoNegativos


class TransacaoEntrada(Entrada):
    titulo: Texto
    data: Data
    categoria: Texto
    tipo: Annotated[Any, Field(default=None)]
    valor: CentavosPositivos
    origemTipo: Annotated[Any, Field(default=None)]
    origemId: Inteiro()


class MetaEntrada(Entrada):
    """valorAtual só vale na criação (vira o primeiro aporte); ao editar é ignorado, como na v1."""
    titulo: Texto
    valorAlvo: CentavosPositivos
    valorAtual: Annotated[Any, Field(default=None)]
    categoria: TextoOpcional
    dataLimite: DataOpcional
    prioridade: Prioridade


class ValorInicialMeta(Entrada):
    valorAtual: CentavosOpcionais


class AporteEntrada(Entrada):
    valor: CentavosPositivos
    contaId: Inteiro()


class ApagarMetaEntrada(Entrada):
    confirmar: Booleano


class PlanejadaEntrada(Entrada):
    nome: Texto
    categoria: TextoOpcional
    valorEstimado: CentavosOpcionais
    dataDesejada: DataOpcional
    prioridade: Prioridade
    comprado: Booleano


class RapidaEntrada(Entrada):
    nome: Texto
    quantidade: Inteiro(1)


class RapidaAtualizacao(Entrada):
    valorReal: CentavosOpcionais
    marcado: Booleano


class FinalizarRapidasEntrada(Entrada):
    titulo: TextoOpcional
    categoria: TextoOpcional
    origemTipo: Annotated[Any, Field(default=None)]
    origemId: Inteiro()


Tipo = Literal["income", "expense"]
