"""Ciclos de fatura: em qual fatura cada compra cai.

Uma fatura é identificada pela sua data de vencimento.
Regra: compras ANTES do dia do fechamento entram na fatura que fecha naquele
mês; compras DEPOIS vão para a seguinte. Compras NO dia do fechamento seguem
a configuração do cartão (padrão: seguinte) e são sinalizadas como 'em dúvida',
porque o processamento do banco pode variar.
"""

import calendar
from dataclasses import dataclass
from datetime import date


class ConfiguracaoInvalida(ValueError):
    """Dias de fechamento ou vencimento fora do intervalo 1–31."""


@dataclass(frozen=True)
class ConfigCartao:
    dia_fechamento: int
    dia_vencimento: int
    # Cada banco tem um critério para compras feitas NO dia do fechamento.
    # True (padrão): vão para a fatura seguinte. False: entram na fatura que está fechando.
    fechamento_vai_para_seguinte: bool = True

    def __post_init__(self) -> None:
        for nome, dia in (("fechamento", self.dia_fechamento), ("vencimento", self.dia_vencimento)):
            if not 1 <= dia <= 31:
                raise ConfiguracaoInvalida(f"Dia de {nome} deve estar entre 1 e 31.")


@dataclass(frozen=True)
class Ciclo:
    fechamento: date
    vencimento: date

    @property
    def referencia(self) -> str:
        """Ex.: '01/2027' para a fatura que vence em janeiro de 2027."""
        return f"{self.vencimento:%m/%Y}"


@dataclass(frozen=True)
class Enquadramento:
    ciclo: Ciclo
    duvida_fechamento: bool


def _somar_meses(ano: int, mes: int, meses: int) -> tuple[int, int]:
    total = ano * 12 + (mes - 1) + meses
    return total // 12, total % 12 + 1


def _dia_no_mes(ano: int, mes: int, dia: int) -> date:
    """Data com o dia ajustado ao tamanho do mês (dia 31 em fevereiro vira 28/29)."""
    ultimo = calendar.monthrange(ano, mes)[1]
    return date(ano, mes, min(dia, ultimo))


def ciclo_que_fecha_em(cfg: ConfigCartao, ano: int, mes: int) -> Ciclo:
    fechamento = _dia_no_mes(ano, mes, cfg.dia_fechamento)
    if cfg.dia_vencimento > cfg.dia_fechamento:
        vencimento = _dia_no_mes(ano, mes, cfg.dia_vencimento)
    else:
        a, m = _somar_meses(ano, mes, 1)
        vencimento = _dia_no_mes(a, m, cfg.dia_vencimento)
    return Ciclo(fechamento, vencimento)


def enquadrar_compra(cfg: ConfigCartao, data_compra: date) -> Enquadramento:
    """Indica a fatura de uma compra à vista (ou da 1ª parcela)."""
    ciclo_do_mes = ciclo_que_fecha_em(cfg, data_compra.year, data_compra.month)
    no_fechamento = data_compra == ciclo_do_mes.fechamento
    if data_compra < ciclo_do_mes.fechamento:
        return Enquadramento(ciclo_do_mes, duvida_fechamento=False)
    if no_fechamento and not cfg.fechamento_vai_para_seguinte:
        return Enquadramento(ciclo_do_mes, duvida_fechamento=True)
    a, m = _somar_meses(data_compra.year, data_compra.month, 1)
    return Enquadramento(
        ciclo_que_fecha_em(cfg, a, m),
        duvida_fechamento=no_fechamento,
    )


def ciclo_posterior(cfg: ConfigCartao, ciclo: Ciclo, meses: int) -> Ciclo:
    """O ciclo que fecha 'meses' depois do ciclo informado."""
    a, m = _somar_meses(ciclo.fechamento.year, ciclo.fechamento.month, meses)
    return ciclo_que_fecha_em(cfg, a, m)
