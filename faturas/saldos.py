"""Totais das faturas, já com o crédito que passa de uma fatura para a seguinte."""

from collections import defaultdict
from datetime import date

from django.db.models import Sum

from nucleo.creditos import SaldoFatura, aplicar_creditos

from .models import Estorno, Fatura, Parcela


def brutos_por_vencimento(cartoes) -> dict[tuple[int, date], int]:
    """(cartão, vencimento) -> saldo inicial + parcelas − estornos confirmados. Pode ser negativo."""
    brutos: dict[tuple[int, date], int] = defaultdict(int)
    for f in Fatura.objects.filter(cartao__in=cartoes).values("cartao_id", "vencimento", "saldo_inicial_centavos"):
        brutos[(f["cartao_id"], f["vencimento"])] += f["saldo_inicial_centavos"]
    somas = (
        Parcela.objects.filter(fatura__cartao__in=cartoes)
        .values("fatura__cartao_id", "fatura__vencimento")
        .annotate(t=Sum("valor_centavos"))
    )
    for s in somas:
        brutos[(s["fatura__cartao_id"], s["fatura__vencimento"])] += s["t"]
    estornos = (
        Estorno.objects.filter(cartao__in=cartoes, fatura__isnull=False)
        .values("fatura__cartao_id", "fatura__vencimento")
        .annotate(t=Sum("valor_centavos"))
    )
    for e in estornos:
        brutos[(e["fatura__cartao_id"], e["fatura__vencimento"])] -= e["t"]
    return brutos


def saldos_por_vencimento(cartoes) -> dict[tuple[int, date], SaldoFatura]:
    return aplicar_creditos(brutos_por_vencimento(cartoes))


def saldo_da_fatura(cartao, vencimento: date) -> SaldoFatura:
    """Saldo de uma fatura. Sem fatura gravada, conta só o crédito que chega até ela."""
    saldos = saldos_por_vencimento([cartao])
    if (cartao.pk, vencimento) in saldos:
        return saldos[(cartao.pk, vencimento)]
    anteriores = [v for (c, v) in saldos if c == cartao.pk and v < vencimento]
    credito = saldos[(cartao.pk, max(anteriores))].credito_seguinte if anteriores else 0
    return SaldoFatura(0, credito, 0, credito)
