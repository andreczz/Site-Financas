"""Ciclos de fatura: em qual fatura cada compra cai.

Uma fatura é identificada pela sua data de vencimento.
Regra: compras ANTES do dia do fechamento entram na fatura que fecha naquele
ciclo; compras DEPOIS vão para a seguinte. Compras NO dia do fechamento seguem
a configuração do cartão (padrão: seguinte) e são sinalizadas como 'em dúvida',
porque o processamento do banco pode variar.

Há dois jeitos de o banco definir o fechamento:
- dia fixo do mês (ex.: fecha dia 25);
- um número fixo de dias antes do vencimento (ex.: 8 dias antes do dia 10).
  Nesse caso o dia do fechamento muda conforme o tamanho do mês.

Quando a pessoa troca as datas do cartão, as faturas já abertas continuam
como estavam e as novas datas valem a partir da fatura seguinte. A classe
`Linha` junta as regras antigas e a atual numa só sequência de ciclos.
"""

import calendar
from dataclasses import dataclass
from datetime import date, timedelta


class ConfiguracaoInvalida(ValueError):
    """Dias de fechamento ou vencimento fora do intervalo permitido."""


MAX_DIAS_ANTES = 25
# Na troca de datas, o primeiro ciclo com a regra nova dura pelo menos isso.
# Evita uma fatura de 1 ou 2 dias; os bancos trabalham com ciclos de 15 a 45 dias.
MIN_DIAS_TRANSICAO = 15


@dataclass(frozen=True)
class ConfigCartao:
    dia_fechamento: int | None
    dia_vencimento: int
    # Cada banco tem um critério para compras feitas NO dia do fechamento.
    # True (padrão): vão para a fatura seguinte. False: entram na fatura que está fechando.
    fechamento_vai_para_seguinte: bool = True
    # Preenchido quando o banco fecha um número fixo de dias antes do vencimento.
    dias_antes_vencimento: int | None = None

    def __post_init__(self) -> None:
        if not 1 <= self.dia_vencimento <= 31:
            raise ConfiguracaoInvalida("Dia de vencimento deve estar entre 1 e 31.")
        if self.dias_antes_vencimento is not None:
            if not 1 <= self.dias_antes_vencimento <= MAX_DIAS_ANTES:
                raise ConfiguracaoInvalida(f"O fechamento deve ser de 1 a {MAX_DIAS_ANTES} dias antes do vencimento.")
        elif self.dia_fechamento is None or not 1 <= self.dia_fechamento <= 31:
            raise ConfiguracaoInvalida("Dia de fechamento deve estar entre 1 e 31.")

    @property
    def fecha_dias_antes(self) -> bool:
        return self.dias_antes_vencimento is not None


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
    """Ciclo de 'número' (ano, mês). Fechamento por dia fixo: o que fecha nesse mês.
    Fechamento por dias antes: o que vence nesse mês."""
    if cfg.fecha_dias_antes:
        vencimento = _dia_no_mes(ano, mes, cfg.dia_vencimento)
        return Ciclo(vencimento - timedelta(days=cfg.dias_antes_vencimento), vencimento)
    fechamento = _dia_no_mes(ano, mes, cfg.dia_fechamento)
    if cfg.dia_vencimento > cfg.dia_fechamento:
        vencimento = _dia_no_mes(ano, mes, cfg.dia_vencimento)
    else:
        a, m = _somar_meses(ano, mes, 1)
        vencimento = _dia_no_mes(a, m, cfg.dia_vencimento)
    return Ciclo(fechamento, vencimento)


def _mes_do_ciclo(cfg: ConfigCartao, ciclo: Ciclo) -> tuple[int, int]:
    base = ciclo.vencimento if cfg.fecha_dias_antes else ciclo.fechamento
    return base.year, base.month


def _enquadrar_simples(cfg: ConfigCartao, data_compra: date) -> Enquadramento:
    a, m = _somar_meses(data_compra.year, data_compra.month, -1)
    for _ in range(4):  # no máximo alguns meses à frente
        ciclo = ciclo_que_fecha_em(cfg, a, m)
        if data_compra < ciclo.fechamento:
            return Enquadramento(ciclo, duvida_fechamento=False)
        if data_compra == ciclo.fechamento:
            if not cfg.fechamento_vai_para_seguinte:
                return Enquadramento(ciclo, duvida_fechamento=True)
            a, m = _somar_meses(a, m, 1)
            return Enquadramento(ciclo_que_fecha_em(cfg, a, m), duvida_fechamento=True)
        a, m = _somar_meses(a, m, 1)
    raise AssertionError("Ciclo não encontrado")  # pragma: no cover


def _posterior_simples(cfg: ConfigCartao, ciclo: Ciclo, meses: int) -> Ciclo:
    a, m = _somar_meses(*_mes_do_ciclo(cfg, ciclo), meses)
    return ciclo_que_fecha_em(cfg, a, m)


@dataclass(frozen=True)
class RegraAntiga:
    """Regra que valeu até o ciclo `ultimo` (inclusive)."""

    config: ConfigCartao
    ultimo: Ciclo


class Linha:
    """Sequência de ciclos de um cartão, considerando trocas de datas.

    `antigas` vem em ordem cronológica; `atual` vale depois do último ciclo
    da última regra antiga.
    """

    def __init__(self, atual: ConfigCartao, antigas: list[RegraAntiga] | None = None):
        self.atual = atual
        self.antigas = list(antigas or [])

    def _segmentos(self):
        anterior = None
        for regra in self.antigas:
            yield regra.config, anterior, regra.ultimo
            anterior = regra.ultimo
        yield self.atual, anterior, None

    @staticmethod
    def _ajustar_transicao(cfg: ConfigCartao, ciclo: Ciclo, anterior: Ciclo | None) -> Ciclo:
        if anterior is None:
            return ciclo
        while (
            (ciclo.fechamento - anterior.fechamento).days < MIN_DIAS_TRANSICAO
            or ciclo.vencimento <= anterior.vencimento
        ):
            ciclo = _posterior_simples(cfg, ciclo, 1)
        return ciclo

    def enquadrar(self, data_compra: date) -> Enquadramento:
        for cfg, anterior, ultimo in self._segmentos():
            if anterior is not None and data_compra < anterior.fechamento:
                continue
            e = _enquadrar_simples(cfg, data_compra)
            ciclo = self._ajustar_transicao(cfg, e.ciclo, anterior)
            duvida = e.duvida_fechamento and ciclo == e.ciclo
            if anterior is not None and data_compra == anterior.fechamento:
                # Chegou aqui porque a regra antiga manda o dia do fechamento para a fatura seguinte.
                duvida = True
            if ultimo is None or ciclo.fechamento <= ultimo.fechamento:
                return Enquadramento(ciclo, duvida)
        raise AssertionError("Ciclo não encontrado")  # pragma: no cover

    def deslocar(self, ciclo: Ciclo, quantidade: int) -> Ciclo:
        if not self.antigas:
            return _posterior_simples(self.atual, ciclo, quantidade)
        for _ in range(abs(quantidade)):
            ciclo = self._seguinte(ciclo) if quantidade > 0 else self._anterior(ciclo)
        return ciclo

    def _seguinte(self, ciclo: Ciclo) -> Ciclo:
        return self.enquadrar(ciclo.fechamento + timedelta(days=1)).ciclo

    def _anterior(self, ciclo: Ciclo) -> Ciclo:
        dia = ciclo.fechamento - timedelta(days=1)
        for _ in range(120):
            candidato = self.enquadrar(dia).ciclo
            if candidato != ciclo and candidato.vencimento < ciclo.vencimento:
                return candidato
            dia -= timedelta(days=1)
        raise AssertionError("Ciclo anterior não encontrado")  # pragma: no cover


def _como_linha(cfg) -> Linha:
    return cfg if isinstance(cfg, Linha) else Linha(cfg)


def enquadrar_compra(cfg: "ConfigCartao | Linha", data_compra: date) -> Enquadramento:
    """Indica a fatura de uma compra à vista (ou da 1ª parcela)."""
    return _como_linha(cfg).enquadrar(data_compra)


def ciclo_posterior(cfg: "ConfigCartao | Linha", ciclo: Ciclo, meses: int) -> Ciclo:
    """O ciclo 'meses' depois (ou antes, se negativo) do ciclo informado."""
    return _como_linha(cfg).deslocar(ciclo, meses)
