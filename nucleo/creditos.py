"""Crédito que passa de uma fatura para a seguinte.

Quando os estornos de uma fatura passam do que ela tem de compras, a fatura fica em
R$ 0,00 e a sobra vira crédito, descontado das faturas seguintes do mesmo cartão,
em ordem de vencimento, como fazem os bancos. Nada disso é gravado: é sempre
recalculado a partir das faturas e estornos, para nunca ficar fora de sincronia.
"""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class SaldoFatura:
    bruto: int  # saldo inicial + parcelas − estornos desta fatura (pode ser negativo)
    credito_anterior: int  # crédito que chegou das faturas anteriores
    total: int  # o que a pessoa paga: nunca negativo
    credito_seguinte: int  # sobra que passa para a próxima fatura


def aplicar_creditos(brutos: dict[tuple[int, date], int]) -> dict[tuple[int, date], SaldoFatura]:
    """(cartão, vencimento) -> valor bruto  ==>  (cartão, vencimento) -> SaldoFatura."""
    saldos: dict[tuple[int, date], SaldoFatura] = {}
    credito: dict[int, int] = {}
    for (cartao, vencimento) in sorted(brutos):
        bruto = brutos[(cartao, vencimento)]
        vindo = credito.get(cartao, 0)
        liquido = bruto - vindo
        # Sobrando crédito, a fatura zera e o restante segue adiante.
        total, sobra = (0, -liquido) if liquido < 0 else (liquido, 0)
        saldos[(cartao, vencimento)] = SaldoFatura(bruto, vindo, total, sobra)
        credito[cartao] = sobra
    return saldos
