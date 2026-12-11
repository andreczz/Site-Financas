"""Importação da fatura em PDF do banco: planejar (conferência) e aplicar.

O plano é só dados simples (vai para a sessão entre a leitura e a confirmação);
o arquivo e a senha nunca são guardados.
"""

from datetime import date

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from nucleo.categorias import categorizar
from nucleo.ciclos import ciclo_posterior
from nucleo.fatura_pdf import ErroLeitura, FaturaLida

from .models import Compra, Fatura, Parcela
from .servicos import obter_fatura

TOLERANCIA_DIAS = 3  # compra já registrada: mesmo valor e data até 3 dias de diferença


def ciclo_do_vencimento(cartao, vencimento: date):
    """O ciclo do cartão que vence nesse dia, ou None se as datas do cartão não batem."""
    linha = cartao.linha
    perto = linha.enquadrar(vencimento).ciclo
    for passo in range(-3, 4):
        ciclo = linha.deslocar(perto, passo)
        if ciclo.vencimento == vencimento:
            return ciclo
    return None


def _motivo_vencimento(cartao, vencimento: date) -> str:
    """Explica por que o vencimento do arquivo não bate com nenhuma fatura do cartão."""
    inicio = f"O arquivo é da fatura que vence em {vencimento:%d/%m/%Y}."
    linha = cartao.linha
    perto = linha.enquadrar(vencimento).ciclo
    mesmo_mes = [linha.deslocar(perto, k) for k in range(-2, 3)]
    mesmo_mes = [c for c in mesmo_mes if (c.vencimento.year, c.vencimento.month) == (vencimento.year, vencimento.month)]
    if not mesmo_mes:
        return f"{inicio} Esse mês não tem fatura no @{cartao.apelido}. Confira se escolheu o cartão certo."
    no_app = mesmo_mes[0].vencimento
    if any(r.ultimo.vencimento >= no_app for r in linha.antigas):
        return (f"{inicio} No app, a fatura desse mês do @{cartao.apelido} vence em {no_app:%d/%m/%Y}, "
                f"porque o cartão usava outras datas nessa época. Confira as datas em Cartões.")
    return (f"{inicio} No app, a fatura desse mês do @{cartao.apelido} vence em {no_app:%d/%m/%Y}. "
            f"Confira se escolheu o cartão certo ou as datas do cartão em Cartões.")


def planejar(usuario, cartao, lida: FaturaLida) -> dict:
    if cartao.usuario_id != usuario.pk:
        raise PermissionDenied
    ciclo = ciclo_do_vencimento(cartao, lida.vencimento)
    if ciclo is None:
        raise ErroLeitura(_motivo_vencimento(cartao, lida.vencimento))
    fatura = Fatura.objects.filter(cartao=cartao, vencimento=ciclo.vencimento).first()
    # Procura também nas faturas vizinhas: o fechamento do banco pode cair um dia diferente
    # do cadastrado, e uma compra registrada no app pode ter entrado na fatura ao lado.
    linha = cartao.linha
    vizinhas = [linha.deslocar(ciclo, k).vencimento for k in (-1, 0, 1)]
    existentes = list(
        Parcela.objects.filter(fatura__cartao=cartao, fatura__vencimento__in=vizinhas,
                               compra__cancelada_em__isnull=True)
        .values_list("pk", "valor_centavos", "numero", "compra__data_compra")
    )
    usados = set()
    itens = []
    for i, linha in enumerate(lida.compras):
        situacao = "nova"
        for pk, valor, numero, data_compra in existentes:
            if pk in usados or valor != linha.valor_centavos:
                continue
            perto = abs((data_compra - linha.data).days) <= TOLERANCIA_DIAS
            mesma_parcela = linha.parcela and linha.parcela > 1 and numero == linha.parcela
            if perto or mesma_parcela:
                usados.add(pk)
                situacao = "registrada"
                break
        itens.append({
            "i": i, "data": linha.data.isoformat(), "descricao": linha.descricao,
            "valor": linha.valor_centavos, "parcela": linha.parcela, "de": linha.de,
            "categoria": str(categorizar(linha.descricao)), "situacao": situacao,
        })
    return {
        "cartao": cartao.pk,
        "vencimento": ciclo.vencimento.isoformat(),
        "total_devido": lida.total_devido,
        "saldo_inicial": fatura.saldo_inicial_centavos if fatura else 0,
        "itens": itens,
        "creditos": [{"texto": c.texto, "valor": c.valor_centavos} for c in lida.creditos],
    }


@transaction.atomic
def aplicar(usuario, plano: dict, escolhidos: set[int]) -> int:
    """Grava as compras escolhidas na conferência. Devolve quantas entraram."""
    from .models import Cartao

    cartao = Cartao.objects.filter(pk=plano["cartao"], usuario=usuario).first()
    if cartao is None:
        raise PermissionDenied
    ciclo = ciclo_do_vencimento(cartao, date.fromisoformat(plano["vencimento"]))
    if ciclo is None:
        raise ValidationError("As datas do cartão mudaram. Leia a fatura de novo.")
    itens = [it for it in plano["itens"] if it["i"] in escolhidos]
    if not itens:
        return 0
    fatura = Fatura.objects.select_for_update().get(pk=obter_fatura(cartao, ciclo).pk)
    if fatura.saldo_inicial_centavos:
        # O "valor atual da fatura" informado no cadastro do cartão vira as compras do arquivo.
        fatura.saldo_inicial_centavos = 0
        fatura.save(update_fields=["saldo_inicial_centavos"])
    for it in itens:
        numero, total = it["parcela"] or 1, it["de"] or 1
        compra = Compra(
            cartao=cartao,
            descricao=it["descricao"],
            valor_total_centavos=it["valor"] * total,
            quantidade_parcelas=total,
            parcela_inicial=numero,
            data_compra=date.fromisoformat(it["data"]),
            importada=True,
        )
        categoria = categorizar(it["descricao"])
        compra.categoria, compra.subcategoria = categoria.nome, categoria.subcategoria or ""
        compra.full_clean()
        compra.save()
        Parcela.objects.bulk_create([
            Parcela(compra=compra, fatura=obter_fatura(cartao, ciclo_posterior(cartao.linha, ciclo, k)),
                    numero=n, valor_centavos=it["valor"])
            for k, n in enumerate(range(numero, total + 1))
        ])
    return len(itens)
