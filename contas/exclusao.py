"""Exclusão definitiva de uma conta e de tudo que está nela (direito previsto na LGPD)."""

from django.db import transaction


@transaction.atomic
def excluir_conta(usuario) -> None:
    """Apaga a conta e todos os dados dela, tudo ou nada.

    Compras, parcelas e estornos são protegidos contra exclusão acidental,
    por isso a ordem importa: primeiro o que depende, por último o que é referenciado.
    Também some o que o allauth guarda (e-mails, 2FA, chaves, aparelhos).
    """
    from faturas.models import Cartao, Compra, Estorno, Fatura, Parcela

    cartoes = Cartao.objects.filter(usuario=usuario)
    Estorno.objects.filter(cartao__in=cartoes).delete()
    Parcela.objects.filter(compra__cartao__in=cartoes).delete()
    Compra.objects.filter(cartao__in=cartoes).delete()  # o histórico sai junto (cascata)
    Fatura.objects.filter(cartao__in=cartoes).delete()
    cartoes.delete()  # as regras antigas saem junto (cascata)
    usuario.delete()
