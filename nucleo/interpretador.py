"""Interpretação do texto livre digitado pelo usuário.

Exemplos aceitos (uma compra por linha ou separadas por ';'):
    R$ 50 iFood
    100 reais videogame
    Uber 27,90
    videogame 600 em 3x
    Mercado 150 ontem
    Restaurante 80 05/12 @nubank
    relógio 100 parcela 3/4      (parcelas em andamento: valor da parcela)

Esta é a camada de regras (gratuita e local). Quando ela não entende uma
linha, devolve um erro claro em vez de adivinhar — nunca inventa valores.
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from .categorias import Categoria, categorizar, normalizar
from .dinheiro import ValorInvalido, texto_para_centavos
from .parcelas import PRIMEIRA_PARCELA

FUSO_BRASILIA = ZoneInfo("America/Sao_Paulo")
TAMANHO_MAXIMO_DESCRICAO = 120

_RE_CARTAO = re.compile(r"(?<!\w)@([\w-]{1,30})", re.UNICODE)
_RE_DATA = re.compile(r"(?<![\d/])(\d{1,2})/(\d{1,2})(?:/(\d{2}|\d{4}))?(?![\d/])")
_RE_DATA_RELATIVA = re.compile(r"(?<!\w)(anteontem|ontem|hoje)(?!\w)", re.IGNORECASE)
# "parcela 3/4" ou "parcela 3 de 4": compra parcelada que começou antes de usar o app.
_RE_PARCELA_EM_ANDAMENTO = re.compile(
    r"(?<!\w)parcelas?\s+(\d{1,2})\s*(?:/|de)\s*(\d{1,2})(?![\w/])", re.IGNORECASE
)
_RE_PARCELAS = re.compile(
    r"(?<!\w)(?:em\s+)?(\d{1,2})\s*(?:x|vezes|parcelas)(?!\w)", re.IGNORECASE
)
_RE_VALOR = re.compile(
    r"(?<![\w.,])(?:r\$\s*)?(\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:[.,]\d{1,2})?)"
    r"(?:\s*(?:reais|real))?(?![\w.,])",
    re.IGNORECASE,
)
_PALAVRAS_DE_LIGACAO = {
    "de", "do", "da", "no", "na", "em", "com", "um", "uma", "o", "a",
    "comprei", "gastei", "paguei", "compra",
}


@dataclass(frozen=True)
class CompraInterpretada:
    descricao: str
    valor_centavos: int
    parcelas: int
    data_compra: date
    categoria: Categoria
    apelido_cartao: str | None
    # Parcelas em andamento: qual parcela aparece na fatura aberta. Aí o valor é o da parcela.
    parcela_atual: int | None = None


@dataclass(frozen=True)
class ErroInterpretacao:
    linha: str
    motivo: str


@dataclass
class ResultadoInterpretacao:
    compras: list[CompraInterpretada] = field(default_factory=list)
    erros: list[ErroInterpretacao] = field(default_factory=list)

    def grupos_duplicados(self) -> list[list[int]]:
        """Compras repetidas DENTRO desta mensagem (mesma descrição, valor, data,
        parcelas e cartão). Retorna as posições de cada grupo, para o site pedir
        confirmação antes de registrar.

        Regra combinada: compras iguais enviadas em mensagens diferentes
        (ex.: 'uber 15' às 14h30 e de novo às 14h45) são compras distintas e
        não passam por aqui."""
        grupos: dict[tuple, list[int]] = {}
        for i, c in enumerate(self.compras):
            chave = (
                normalizar(c.descricao), c.valor_centavos, c.data_compra,
                c.parcelas, c.apelido_cartao, c.parcela_atual,
            )
            grupos.setdefault(chave, []).append(i)
        return [posicoes for posicoes in grupos.values() if len(posicoes) > 1]


def hoje_brasilia() -> date:
    return datetime.now(FUSO_BRASILIA).date()


def _extrair_data(texto: str, hoje: date) -> tuple[date, str]:
    m = _RE_DATA_RELATIVA.search(texto)
    if m:
        dias = {"hoje": 0, "ontem": 1, "anteontem": 2}[m.group(1).lower()]
        return hoje - timedelta(days=dias), texto[: m.start()] + texto[m.end() :]

    m = _RE_DATA.search(texto)
    if not m:
        return hoje, texto
    dia, mes, ano = int(m.group(1)), int(m.group(2)), m.group(3)
    try:
        if ano:
            ano_int = int(ano) + (2000 if len(ano) == 2 else 0)
            data = date(ano_int, mes, dia)
        else:
            data = date(hoje.year, mes, dia)
            if data > hoje:  # ex.: digitar 28/12 em janeiro = ano anterior
                data = date(hoje.year - 1, mes, dia)
    except ValueError:
        raise ValueError(f"Data inválida: {m.group(0)}") from None
    if data > hoje:
        raise ValueError("A data da compra não pode ser futura.")
    return data, texto[: m.start()] + texto[m.end() :]


def _limpar_descricao(texto: str) -> str:
    palavras = texto.split()
    while palavras and palavras[0].lower() in _PALAVRAS_DE_LIGACAO:
        palavras.pop(0)
    while palavras and palavras[-1].lower() in _PALAVRAS_DE_LIGACAO:
        palavras.pop()
    descricao = " ".join(palavras).strip(" -:,.")
    return descricao[:TAMANHO_MAXIMO_DESCRICAO]


def interpretar_linha(linha: str, hoje: date) -> CompraInterpretada:
    texto = linha.strip()

    apelido = None
    m = _RE_CARTAO.search(texto)
    if m:
        apelido = m.group(1).lower()
        texto = texto[: m.start()] + texto[m.end() :]

    parcela_atual = None
    m = _RE_PARCELA_EM_ANDAMENTO.search(texto)
    if m:
        parcela_atual, parcelas = int(m.group(1)), int(m.group(2))
        texto = texto[: m.start()] + texto[m.end() :]
        if parcela_atual == 1:
            raise ValueError(PRIMEIRA_PARCELA)
        if parcelas < 2 or not 1 <= parcela_atual <= parcelas:
            raise ValueError("Use parcela atual de total, como 'parcela 3/4'.")
        if _RE_PARCELAS.search(texto):
            raise ValueError("Use 'parcela 3/4' ou 'em 4x', não os dois.")
        if _RE_DATA.search(texto) or _RE_DATA_RELATIVA.search(texto):
            raise ValueError("Parcelas em andamento não levam data: a parcela informada entra na fatura aberta.")

    data_compra, texto = _extrair_data(texto, hoje)

    if parcela_atual is None:
        parcelas = 1
        m = _RE_PARCELAS.search(texto)
        if m:
            parcelas = int(m.group(1))
            texto = texto[: m.start()] + texto[m.end() :]

    valores = list(_RE_VALOR.finditer(texto))
    if not valores:
        raise ValueError("Não encontrei o valor da compra.")
    if len(valores) > 1:
        raise ValueError(
            "Encontrei mais de um número; não sei qual é o valor. "
            "Escreva só um valor por compra."
        )
    m = valores[0]
    try:
        valor = texto_para_centavos(m.group(0))
    except ValorInvalido as erro:
        raise ValueError(str(erro)) from None
    texto = texto[: m.start()] + texto[m.end() :]

    descricao = _limpar_descricao(texto)
    if not descricao:
        raise ValueError("Faltou a descrição da compra.")

    return CompraInterpretada(
        descricao=descricao,
        valor_centavos=valor,
        parcelas=parcelas,
        data_compra=data_compra,
        categoria=categorizar(descricao),
        apelido_cartao=apelido,
        parcela_atual=parcela_atual,
    )


def interpretar(texto: str, hoje: date | None = None) -> ResultadoInterpretacao:
    """Interpreta uma ou várias compras. Linhas com problema vão para 'erros'
    e não impedem o registro das demais."""
    hoje = hoje or hoje_brasilia()
    resultado = ResultadoInterpretacao()
    for linha in re.split(r"[\n;]+", texto):
        if not linha.strip():
            continue
        try:
            resultado.compras.append(interpretar_linha(linha, hoje))
        except ValueError as erro:
            resultado.erros.append(ErroInterpretacao(linha.strip(), str(erro)))
    return resultado
