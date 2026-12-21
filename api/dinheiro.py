"""Dinheiro em centavos inteiros (D4). A API continua recebendo e devolvendo reais
(13.4 ou "13,40"); só o banco guarda inteiros, então somas nunca acumulam erro de float."""
from decimal import ROUND_HALF_UP, Decimal


def para_centavos(reais):
    """13.4 -> 1340; "0.1" -> 10. Usa Decimal(str(x)) para 0.1 + 0.2 não virar 0.30000000000000004."""
    return int((Decimal(str(reais)) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def para_reais(centavos):
    """1340 -> 13.4 (float só na saída, para o JSON)."""
    return None if centavos is None else centavos / 100


def brl(centavos):
    """1234567 -> 'R$ 12.345,67' (mesmo formato das mensagens da v1)."""
    texto = f"{abs(centavos) / 100:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return ("-R$ " if centavos < 0 else "R$ ") + texto
