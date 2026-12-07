"""Valores monetários.

Todos os valores são guardados em CENTAVOS (números inteiros), nunca em
float, para que somas e divisões não gerem erros de arredondamento.
"""

import re
from decimal import Decimal

# Limite de sanidade para um único lançamento (R$ 1.000.000,00).
# Evita que um erro de digitação gere um valor absurdo na fatura.
LIMITE_MAXIMO_CENTAVOS = 1_000_000_00


class ValorInvalido(ValueError):
    """O texto não representa um valor monetário aceitável."""


def texto_para_centavos(texto: str) -> int:
    """Converte textos como '27,90', '1.234,56', '150', '39.90' ou 'R$ 50' em centavos."""
    t = texto.strip().lower()
    for termo in ("r$", "reais", "real"):
        t = t.replace(termo, "")
    t = t.replace(" ", "")

    if not t:
        raise ValorInvalido("Valor vazio.")

    if "," in t:
        # Formato brasileiro: ponto separa milhar, vírgula separa centavos.
        inteiro, _, decimal = t.rpartition(",")
        t = f"{inteiro.replace('.', '')}.{decimal}"
    elif t.count(".") == 1 and len(t.split(".")[1]) in (1, 2):
        pass  # '39.90' -> ponto usado como decimal
    else:
        t = t.replace(".", "")  # '1.234' -> ponto usado como milhar

    if not re.fullmatch(r"\d+(\.\d{1,2})?", t):
        raise ValorInvalido(f"Valor não reconhecido: {texto!r}")

    centavos = int((Decimal(t) * 100).to_integral_value())
    if centavos <= 0:
        raise ValorInvalido("O valor precisa ser maior que zero.")
    if centavos > LIMITE_MAXIMO_CENTAVOS:
        raise ValorInvalido("Valor acima do limite permitido para um lançamento.")
    return centavos


def formatar_brl(centavos: int) -> str:
    """Formata centavos como 'R$ 1.234,56'."""
    sinal = "-" if centavos < 0 else ""
    reais, cents = divmod(abs(centavos), 100)
    reais_fmt = f"{reais:,}".replace(",", ".")
    return f"{sinal}R$ {reais_fmt},{cents:02d}"
