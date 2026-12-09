"""Correções, exclusões e estornos de compras, e os alertas de meta.

Regras:
- Corrigir uma compra refaz as parcelas com os dados novos e guarda o que mudou no histórico.
- Excluir não apaga o registro: as parcelas saem das faturas e a compra fica marcada como excluída.
- Estorno é um registro à parte, ligado à compra. Pendente não abate a fatura; confirmado
  abate a fatura em que apareceu. A soma dos estornos nunca passa do valor da compra.
- Meta é o quanto a pessoa quer gastar por fatura; limite é o que o banco libera.
  Os alertas usam só a meta.
"""

from dataclasses import dataclass
from datetime import date

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from nucleo.categorias import Categoria
from nucleo.dinheiro import formatar_brl
from nucleo.ciclos import Ciclo
from nucleo.parcelas import MAX_PARCELAS, ParcelamentoInvalido, gerar_parcelas, gerar_parcelas_em_andamento

from .models import Cartao, Compra, Estorno, HistoricoCompra, Parcela
from .servicos import apagar_parcelas, criar_parcelas_separando_do_saldo, obter_fatura

FAIXAS_DE_ALERTA = (50, 75, 90, 100)


# ---------- Alertas de meta ----------

@dataclass(frozen=True)
class AlertaMeta:
    faixa: int          # 50, 75, 90 ou 100
    texto: str
    nivel: str          # "aviso", "atencao" ou "estourou"


def alerta_de_meta(antes: int, depois: int, meta: int | None) -> AlertaMeta | None:
    """Alerta quando a fatura cruza uma faixa da meta (50, 75, 90, 100%) ou já está acima dela."""
    if not meta or depois <= antes:
        return None
    if depois > meta:
        excedente = formatar_brl(depois - meta)
        if antes <= meta:
            return AlertaMeta(100, f"Esta compra fez a fatura passar da meta. Está {excedente} acima.", "estourou")
        return AlertaMeta(100, f"A fatura segue acima da meta: {excedente} além do planejado.", "estourou")
    cruzadas = [f for f in FAIXAS_DE_ALERTA if antes * 100 < f * meta <= depois * 100]
    if not cruzadas:
        return None
    faixa = cruzadas[-1]
    resta = formatar_brl(meta - depois)
    if faixa == 100:
        return AlertaMeta(100, "Você atingiu a meta desta fatura.", "estourou")
    nivel = "atencao" if faixa >= 75 else "aviso"
    return AlertaMeta(faixa, f"Você passou de {faixa}% da meta. Restam {resta}.", nivel)


# ---------- Dono ----------

def _garantir_dono(usuario, compra: Compra) -> None:
    if compra.cartao.usuario_id != usuario.pk:
        raise PermissionDenied("Compra não pertence a este usuário.")


def _ativa(compra: Compra) -> None:
    if compra.cancelada_em:
        raise ValidationError("Esta compra foi excluída.")


def total_estornado(compra: Compra) -> int:
    return compra.estornos.aggregate(t=Sum("valor_centavos"))["t"] or 0


# ---------- Correção ----------

@transaction.atomic
def corrigir_compra(
    usuario, compra: Compra, *, descricao: str, valor_centavos: int, quantidade_parcelas: int,
    data_compra: date, cartao: Cartao, categoria: Categoria,
) -> list[str]:
    """Aplica a correção e devolve as frases do que mudou (vazia se nada mudou)."""
    _garantir_dono(usuario, compra)
    if cartao.usuario_id != usuario.pk:
        raise PermissionDenied("Cartão não pertence a este usuário.")
    compra = Compra.objects.select_for_update().get(pk=compra.pk)
    _ativa(compra)
    if compra.em_andamento:
        raise ValidationError("Use a correção de parcelas em andamento para esta compra.")
    if not 1 <= quantidade_parcelas <= MAX_PARCELAS:
        raise ValidationError({"quantidade_parcelas": f"Use de 1 a {MAX_PARCELAS} parcelas."})
    estornado = total_estornado(compra)
    if valor_centavos < estornado:
        raise ValidationError({"valor": f"Já há {formatar_brl(estornado)} em estornos desta compra."})
    if estornado and cartao.pk != compra.cartao_id:
        raise ValidationError({"cartao": "Esta compra tem estornos; não dá para trocar o cartão."})

    mudancas = []
    def anotar(rotulo, antes, depois, formato=str):
        if antes != depois:
            mudancas.append(f"{rotulo}: {formato(antes)} → {formato(depois)}")
    anotar("Descrição", compra.descricao, descricao.strip())
    anotar("Valor", compra.valor_total_centavos, valor_centavos, formatar_brl)
    anotar("Parcelas", compra.quantidade_parcelas, quantidade_parcelas, lambda n: f"{n}x")
    anotar("Data", compra.data_compra, data_compra, lambda d: d.strftime("%d/%m/%Y"))
    anotar("Cartão", compra.cartao.apelido, cartao.apelido, lambda a: f"@{a}")
    atual = Categoria(compra.categoria, compra.subcategoria or None)
    anotar("Categoria", atual, categoria)
    if not mudancas:
        return []

    try:
        linha = cartao.linha
        parcelas = gerar_parcelas(linha, data_compra, valor_centavos, quantidade_parcelas)
    except ParcelamentoInvalido as erro:
        raise ValidationError({"valor": str(erro)}) from None

    compra.descricao = descricao.strip()
    compra.valor_total_centavos = valor_centavos
    compra.quantidade_parcelas = quantidade_parcelas
    compra.data_compra = data_compra
    compra.cartao = cartao
    compra.categoria = categoria.nome
    compra.subcategoria = categoria.subcategoria or ""
    compra.duvida_fechamento = linha.enquadrar(data_compra).duvida_fechamento
    compra.full_clean()
    compra.save()

    apagar_parcelas(compra)
    Parcela.objects.bulk_create([
        Parcela(compra=compra, fatura=obter_fatura(cartao, p.ciclo), numero=p.numero, valor_centavos=p.valor_centavos)
        for p in parcelas
    ])
    HistoricoCompra.objects.create(compra=compra, acao="correcao", detalhes=mudancas)
    return mudancas


@transaction.atomic
def corrigir_parcelas_em_andamento(
    usuario, compra: Compra, *, descricao: str, valor_parcela_centavos: int, total_parcelas: int,
    categoria: Categoria,
) -> list[str]:
    """Correção de uma compra cadastrada como parcelas em andamento.

    A parcela de partida continua na mesma fatura; só mudam valor, total e textos.
    Para trocar de cartão ou de parcela de partida, exclua e cadastre de novo.
    """
    _garantir_dono(usuario, compra)
    compra = Compra.objects.select_for_update().select_related("cartao").get(pk=compra.pk)
    _ativa(compra)
    if total_parcelas < compra.parcela_inicial:
        raise ValidationError({"quantidade_parcelas": (
            f"Esta compra começou a ser acompanhada na parcela {compra.parcela_inicial}; "
            f"o total não pode ser menor que isso."
        )})
    novo_total = valor_parcela_centavos * total_parcelas
    estornado = total_estornado(compra)
    if novo_total < estornado:
        raise ValidationError({"valor": f"Já há {formatar_brl(estornado)} em estornos desta compra."})

    mudancas = []
    def anotar(rotulo, antes, depois, formato=str):
        if antes != depois:
            mudancas.append(f"{rotulo}: {formato(antes)} → {formato(depois)}")
    anotar("Descrição", compra.descricao, descricao.strip())
    anotar("Valor da parcela", compra.valor_parcela_centavos, valor_parcela_centavos, formatar_brl)
    anotar("Parcelas", compra.quantidade_parcelas, total_parcelas, lambda n: f"{n}x")
    anotar("Categoria", Categoria(compra.categoria, compra.subcategoria or None), categoria)
    if not mudancas:
        return []

    primeira = compra.parcelas.select_related("fatura").order_by("numero").first()
    ciclo = Ciclo(primeira.fatura.fechamento, primeira.fatura.vencimento)
    try:
        parcelas = gerar_parcelas_em_andamento(
            compra.cartao.linha, ciclo, valor_parcela_centavos, compra.parcela_inicial, total_parcelas
        )
    except ParcelamentoInvalido as erro:
        raise ValidationError({"valor": str(erro)}) from None

    compra.descricao = descricao.strip()
    compra.valor_total_centavos = novo_total
    compra.quantidade_parcelas = total_parcelas
    compra.categoria = categoria.nome
    compra.subcategoria = categoria.subcategoria or ""
    compra.full_clean()
    compra.save()
    apagar_parcelas(compra)
    criar_parcelas_separando_do_saldo(compra, [
        Parcela(compra=compra, fatura=obter_fatura(compra.cartao, p.ciclo), numero=p.numero,
                valor_centavos=p.valor_centavos)
        for p in parcelas
    ])
    HistoricoCompra.objects.create(compra=compra, acao="correcao", detalhes=mudancas)
    return mudancas


# ---------- Exclusão ----------

@transaction.atomic
def excluir_compra(usuario, compra: Compra) -> None:
    _garantir_dono(usuario, compra)
    compra = Compra.objects.select_for_update().get(pk=compra.pk)
    _ativa(compra)
    if compra.estornos.exists():
        raise ValidationError("Esta compra tem estornos registrados. Exclua os estornos antes.")
    apagar_parcelas(compra)
    compra.cancelada_em = timezone.now()
    compra.save(update_fields=["cancelada_em"])
    HistoricoCompra.objects.create(
        compra=compra, acao="exclusao",
        detalhes=[f"Compra excluída ({formatar_brl(compra.valor_total_centavos)})."],
    )


# ---------- Estornos ----------

@transaction.atomic
def registrar_estorno(usuario, compra: Compra, *, valor_centavos: int, confirmado_em: date | None) -> Estorno:
    """Estorno da compra. Sem data: fica pendente. Com data: entra na fatura dessa data."""
    _garantir_dono(usuario, compra)
    compra = Compra.objects.select_for_update().get(pk=compra.pk)
    _ativa(compra)
    disponivel = compra.valor_total_centavos - total_estornado(compra)
    if valor_centavos < 1:
        raise ValidationError({"valor": "Informe o valor do estorno."})
    if valor_centavos > disponivel:
        raise ValidationError({"valor": f"O estorno passa do valor da compra. Ainda dá para estornar até {formatar_brl(disponivel)}."})
    estorno = Estorno(
        cartao=compra.cartao, compra=compra, descricao=compra.descricao, valor_centavos=valor_centavos,
    )
    if confirmado_em:
        estorno.confirmado_em = confirmado_em
        estorno.fatura = obter_fatura(compra.cartao, compra.cartao.linha.enquadrar(confirmado_em).ciclo)
    estorno.full_clean()
    estorno.save()
    situacao = "pendente" if estorno.pendente else f"na fatura {estorno.fatura.vencimento:%m/%Y}"
    HistoricoCompra.objects.create(
        compra=compra, acao="estorno", detalhes=[f"Estorno de {formatar_brl(valor_centavos)} ({situacao})."],
    )
    return estorno


def _estorno_do_usuario(usuario, estorno: Estorno) -> Estorno:
    if estorno.cartao.usuario_id != usuario.pk:
        raise PermissionDenied("Estorno não pertence a este usuário.")
    return Estorno.objects.select_for_update().get(pk=estorno.pk)


@transaction.atomic
def confirmar_estorno(usuario, estorno: Estorno, quando: date) -> Estorno:
    """O estorno apareceu na fatura: passa a abater o total da fatura dessa data."""
    estorno = _estorno_do_usuario(usuario, estorno)
    if not estorno.pendente:
        return estorno
    estorno.confirmado_em = quando
    estorno.fatura = obter_fatura(estorno.cartao, estorno.cartao.linha.enquadrar(quando).ciclo)
    estorno.save(update_fields=["confirmado_em", "fatura"])
    if estorno.compra_id:
        HistoricoCompra.objects.create(
            compra=estorno.compra, acao="estorno",
            detalhes=[f"Estorno de {formatar_brl(estorno.valor_centavos)} confirmado na fatura {estorno.fatura.vencimento:%m/%Y}."],
        )
    return estorno


@transaction.atomic
def excluir_estorno(usuario, estorno: Estorno) -> None:
    estorno = _estorno_do_usuario(usuario, estorno)
    if estorno.compra_id:
        HistoricoCompra.objects.create(
            compra=estorno.compra, acao="estorno",
            detalhes=[f"Estorno de {formatar_brl(estorno.valor_centavos)} removido."],
        )
    estorno.delete()
