"""Dados dos resumos (gadgets) da tela Início.

Tudo é calculado a partir dos cartões da própria pessoa, com poucas consultas.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

from django.db import models
from django.db.models import Sum

from nucleo.ciclos import Ciclo

from .models import Cartao, Estorno
from .saldos import saldos_por_vencimento

MESES_CURTOS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


@dataclass
class FaturaDoCartao:
    cartao: Cartao
    ciclo: Ciclo
    total: int
    meta: int | None
    dias_fechamento: int
    # Parcelas já contratadas deste cartão, a partir do mês seguinte ao da fatura aberta.
    meses_futuros: list = field(default_factory=list)
    total_futuro: int = 0

    @property
    def meses_curtos(self) -> list:
        return self.meses_futuros[:3]

    @property
    def proximo_mes(self):
        return self.meses_futuros[0] if self.meses_futuros else None

    @property
    def meta_percentual(self) -> int | None:
        return self.total * 100 // self.meta if self.meta else None

    @property
    def falta_meta(self) -> int:
        return self.meta - self.total if self.meta and self.total < self.meta else 0

    @property
    def excesso_meta(self) -> int:
        return self.total - self.meta if self.meta and self.total > self.meta else 0

    @property
    def aviso(self) -> str:
        """Frase curta para o Início quando a fatura está perto ou acima da meta (90% ou mais)."""
        p = self.meta_percentual
        if p is None or p < 90:
            return ""
        if self.total > self.meta:
            return f"@{self.cartao.apelido} passou da meta."
        if p >= 100:
            return f"@{self.cartao.apelido} atingiu a meta."
        return f"@{self.cartao.apelido} já usou {p}% da meta."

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
    altura: int = 0  # 0 a 10, para a coluna do gráfico com todos os meses (gadget grande)
    altura_curta: int = 0  # o mesmo, comparando só os 3 primeiros meses (gadget médio)
    por_cartao: list = field(default_factory=list)  # no widget de todos os cartões: [(cartão, total)]

    @property
    def rotulo(self) -> str:
        return MESES_CURTOS[self.mes - 1]


@dataclass
class ResumoInicio:
    faturas: list[FaturaDoCartao] = field(default_factory=list)
    vencimentos: list[Vencimento] = field(default_factory=list)
    meses_futuros: list[MesFuturo] = field(default_factory=list)
    total_futuro: int = 0
    estornos_pendentes: int = 0
    valor_estornos_pendentes: int = 0

    @property
    def avisos(self) -> list[tuple[str, str]]:
        """(frase, nível): vermelho ao atingir ou passar da meta; âmbar entre 90% e 99%."""
        return [(f.aviso, f.nivel or "atencao") for f in self.faturas if f.aviso]

    @property
    def meses_curtos(self) -> list[MesFuturo]:
        return self.meses_futuros[:3]

    @property
    def proximo_mes(self) -> "MesFuturo | None":
        return self.meses_futuros[0] if self.meses_futuros else None

    @property
    def total_aberto(self) -> int:
        return sum(f.total for f in self.faturas)


def resumo_inicio(usuario, hoje: date, meses: int = 6) -> ResumoInicio:
    cartoes = list(Cartao.objects.do_usuario(usuario).prefetch_related("regras_antigas"))
    resumo = ResumoInicio()
    if not cartoes:
        return resumo
    # Totais já com o crédito de estornos que passou de uma fatura para a seguinte.
    totais = {chave: s.total for chave, s in saldos_por_vencimento(cartoes).items()}

    # Mês seguinte ao do vencimento mais cedo entre as faturas abertas: início do gráfico.
    futuros: dict[tuple[int, int], int] = defaultdict(int)
    futuros_do_cartao: dict[int, dict[tuple[int, int], int]] = defaultdict(lambda: defaultdict(int))
    futuros_por_cartao: dict[tuple[int, int], list] = defaultdict(list)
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
                futuros_do_cartao[cartao.pk][(vencimento.year, vencimento.month)] += total
                futuros_por_cartao[(vencimento.year, vencimento.month)].append((cartao, total))
                resumo.total_futuro += total

    pendentes = Estorno.objects.filter(cartao__in=cartoes, fatura__isnull=True).aggregate(
        n=models.Count("pk"), t=Sum("valor_centavos"),
    )
    resumo.estornos_pendentes, resumo.valor_estornos_pendentes = pendentes["n"], pendentes["t"] or 0

    resumo.vencimentos.sort(key=lambda v: v.data)
    resumo.vencimentos = resumo.vencimentos[:8]  # o gadget mostra 1, 4 ou 8, conforme o tamanho

    primeiro = min(f.ciclo.vencimento for f in resumo.faturas)
    resumo.meses_futuros = _meses_depois(primeiro, futuros, meses, futuros_por_cartao)
    for f in resumo.faturas:  # cada cartão tem os seus widgets de parcelas futuras
        do_cartao = futuros_do_cartao[f.cartao.pk]
        f.meses_futuros = _meses_depois(f.ciclo.vencimento, do_cartao, meses)
        f.total_futuro = sum(do_cartao.values())
    return resumo


def _meses_depois(vencimento: date, totais: dict, meses: int, por_cartao: dict | None = None) -> list[MesFuturo]:
    """Os `meses` seguintes ao mês do vencimento, com a altura das colunas do gráfico."""
    lista, ano, mes = [], vencimento.year, vencimento.month
    for _ in range(meses):
        ano, mes = (ano + 1, 1) if mes == 12 else (ano, mes + 1)
        lista.append(MesFuturo(ano, mes, totais.get((ano, mes), 0), por_cartao=(por_cartao or {}).get((ano, mes), [])))
    maior = max((m.total for m in lista), default=0)
    for m in lista:
        m.altura = round(m.total * 10 / maior) if maior else 0
    maior_curto = max((m.total for m in lista[:3]), default=0)
    for m in lista[:3]:
        m.altura_curta = round(m.total * 10 / maior_curto) if maior_curto else 0
    return lista
