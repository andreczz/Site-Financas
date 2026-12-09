"""Compras parceladas: divisão do valor e distribuição pelas faturas."""

from dataclasses import dataclass
from datetime import date

from .ciclos import Ciclo, ConfigCartao, ciclo_posterior, enquadrar_compra

MAX_PARCELAS = 48
PRIMEIRA_PARCELA = "Se é a 1ª parcela, registre como compra nova, com o valor total (ex.: relógio 400 em 4x)."


class ParcelamentoInvalido(ValueError):
    """Quantidade de parcelas ou valor incompatível."""


@dataclass(frozen=True)
class Parcela:
    numero: int
    total_parcelas: int
    valor_centavos: int
    ciclo: Ciclo


def dividir_em_parcelas(total_centavos: int, quantidade: int) -> list[int]:
    """Divide o total sem perder centavos. A diferença do arredondamento
    fica na 1ª parcela, como a maioria dos bancos faz.
    Ex.: R$ 100,00 em 3x -> 33,34 + 33,33 + 33,33."""
    if not 1 <= quantidade <= MAX_PARCELAS:
        raise ParcelamentoInvalido(f"O número de parcelas deve estar entre 1 e {MAX_PARCELAS}.")
    if total_centavos < quantidade:
        raise ParcelamentoInvalido("Valor pequeno demais para essa quantidade de parcelas.")
    base, resto = divmod(total_centavos, quantidade)
    return [base + resto] + [base] * (quantidade - 1)


def gerar_parcelas(
    cfg: ConfigCartao, data_compra: date, total_centavos: int, quantidade: int
) -> list[Parcela]:
    """A 1ª parcela cai na fatura da data da compra; as demais, nas seguintes."""
    primeiro_ciclo = enquadrar_compra(cfg, data_compra).ciclo
    valores = dividir_em_parcelas(total_centavos, quantidade)
    return [
        Parcela(
            numero=i + 1,
            total_parcelas=quantidade,
            valor_centavos=valor,
            ciclo=ciclo_posterior(cfg, primeiro_ciclo, i),
        )
        for i, valor in enumerate(valores)
    ]


def gerar_parcelas_em_andamento(
    cfg: "ConfigCartao", ciclo_atual: Ciclo, valor_parcela_centavos: int, parcela_atual: int, total_parcelas: int
) -> list[Parcela]:
    """Compra parcelada feita antes de a pessoa usar o app.

    Ela informa o valor da parcela e qual parcela aparece em `ciclo_atual` (ex.: 3 de 4).
    Só as parcelas daqui para a frente são geradas: as anteriores já foram pagas.
    """
    if not 2 <= total_parcelas <= MAX_PARCELAS:
        raise ParcelamentoInvalido(f"O total de parcelas deve estar entre 2 e {MAX_PARCELAS}.")
    if parcela_atual > total_parcelas:
        raise ParcelamentoInvalido("A parcela desta fatura não pode passar do total de parcelas.")
    if parcela_atual < 2:
        raise ParcelamentoInvalido(PRIMEIRA_PARCELA)
    if valor_parcela_centavos < 1:
        raise ParcelamentoInvalido("Informe o valor da parcela.")
    return [
        Parcela(
            numero=numero,
            total_parcelas=total_parcelas,
            valor_centavos=valor_parcela_centavos,
            ciclo=ciclo_posterior(cfg, ciclo_atual, numero - parcela_atual),
        )
        for numero in range(parcela_atual, total_parcelas + 1)
    ]
