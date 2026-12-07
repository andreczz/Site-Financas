"""Dados dos resumos (gadgets) da tela Início.

Tudo é calculado a partir dos cartões da própria pessoa, com poucas consultas.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

from django.db.models import Sum

from nucleo.ciclos import Ciclo

from .models import Cartao, Fatura, Parcela

MESES_CURTOS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


@dataclass
class FaturaDoCartao:
    cartao: Cartao
    ciclo: Ciclo
    total: int
    meta: int | None
    dias_fechamento: int

    @property
    def meta_percentual(self) -> int | None:
        return self.total * 100 // self.meta if self.meta else None

    @property
    def nivel(self) -> str:
        p = self.meta_percentual
        if p is None:
            return ""
        return "estourou" if p >= 100 else "atencao" if p >= 75 else ""


@dataclass
class Vencimento:
    cartao: Cartao
    data: date
    total: int
    fechada: bool


@dataclass
class MesFuturo:
    ano: int
    mes: int
    total: int
    altura: int = 0  # 0 a 10, para a coluna do gráfico

    @property
    def rotulo(self) -> str:
        return MESES_CURTOS[self.mes - 1]


@dataclass
class ResumoInicio:
    faturas: list[FaturaDoCartao] = field(default_factory=list)
    vencimentos: list[Vencimento] = field(default_factory=list)
    meses_futuros: list[MesFuturo] = field(default_factory=list)
    total_futuro: int = 0

    @property
    def total_aberto(self) -> int:
        return sum(f.total for f in self.faturas)


def _totais_por_vencimento(cartoes) -> dict[tuple[int, date], int]:
    """(cartão, vencimento) -> total da fatura (saldo inicial + parcelas)."""
    totais: dict[tuple[int, date], int] = defaultdict(int)
    for f in Fatura.objects.filter(cartao__in=cartoes).values("cartao_id", "vencimento", "saldo_inicial_centavos"):
        totais[(f["cartao_id"], f["vencimento"])] += f["saldo_inicial_centavos"]
    somas = (
        Parcela.objects.filter(fatura__cartao__in=cartoes)
        .values("fatura__cartao_id", "fatura__vencimento")
        .annotate(t=Sum("valor_centavos"))
    )
    for s in somas:
        totais[(s["fatura__cartao_id"], s["fatura__vencimento"])] += s["t"]
    return totais


def resumo_inicio(usuario, hoje: date, meses: int = 3) -> ResumoInicio:
    cartoes = list(Cartao.objects.do_usuario(usuario).prefetch_related("regras_antigas"))
    resumo = ResumoInicio()
    if not cartoes:
        return resumo
    totais = _totais_por_vencimento(cartoes)

    # Mês seguinte ao do vencimento mais cedo entre as faturas abertas: início do gráfico.
    futuros: dict[tuple[int, int], int] = defaultdict(int)
    for cartao in cartoes:
        linha = cartao.linha
        aberta = linha.enquadrar(hoje).ciclo
        resumo.faturas.append(FaturaDoCartao(
            cartao=cartao,
            ciclo=aberta,
            total=totais.get((cartao.pk, aberta.vencimento), 0),
            meta=cartao.meta_centavos,
            dias_fechamento=(aberta.fechamento - hoje).days,
        ))
        # A fatura que já fechou mas ainda não venceu é o próximo pagamento.
        anterior = linha.deslocar(aberta, -1)
        if anterior.vencimento >= hoje:
            total = totais.get((cartao.pk, anterior.vencimento), 0)
            if total:
                resumo.vencimentos.append(Vencimento(cartao, anterior.vencimento, total, fechada=True))
        resumo.vencimentos.append(Vencimento(
            cartao, aberta.vencimento, totais.get((cartao.pk, aberta.vencimento), 0), fechada=False,
        ))
        for (cartao_id, vencimento), total in totais.items():
            if cartao_id == cartao.pk and vencimento > aberta.vencimento and total:
                futuros[(vencimento.year, vencimento.month)] += total
                resumo.total_futuro += total

    resumo.vencimentos.sort(key=lambda v: v.data)
    resumo.vencimentos = resumo.vencimentos[:4]

    primeiro = min(f.ciclo.vencimento for f in resumo.faturas)
    ano, mes = primeiro.year, primeiro.month
    for _ in range(meses):
        ano, mes = (ano + 1, 1) if mes == 12 else (ano, mes + 1)
        resumo.meses_futuros.append(MesFuturo(ano, mes, futuros.get((ano, mes), 0)))
    maior = max((m.total for m in resumo.meses_futuros), default=0)
    for m in resumo.meses_futuros:
        m.altura = round(m.total * 10 / maior) if maior else 0
    return resumo
