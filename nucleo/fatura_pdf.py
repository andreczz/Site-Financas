"""Leitura da fatura em PDF que o banco envia.

Feita a partir da fatura do cartão XP, mas tenta qualquer banco: se encontrar o
vencimento e as linhas de compra, segue; se não, avisa que não conseguiu ler.

O PDF traz o texto de verdade (não é foto), então não precisa de IA: o arquivo é aberto
com a senha, o texto sai com a pypdf e regras fixas reconhecem cada linha de compra.
Tudo acontece na memória: nem o arquivo nem a senha são guardados.
"""

import io
import re
from dataclasses import dataclass, field
from datetime import date

from .dinheiro import ValorInvalido, texto_para_centavos

TAMANHO_MAXIMO = 5 * 1024 * 1024  # 5 MB: uma fatura tem bem menos que isso


class ErroLeitura(Exception):
    """Mensagem pronta para mostrar à pessoa."""


@dataclass(frozen=True)
class LinhaLida:
    data: date
    descricao: str
    valor_centavos: int  # em R$; negativo para pagamentos e créditos
    parcela: int | None = None  # "Parcela 5/10" -> 5
    de: int | None = None  # -> 10

    @property
    def texto(self) -> str:
        parcela = f" - Parcela {self.parcela}/{self.de}" if self.parcela else ""
        return f"{self.data:%d/%m/%y} {self.descricao}{parcela}"


@dataclass
class FaturaLida:
    banco: str
    vencimento: date
    total_devido: int | None
    linhas: list[LinhaLida] = field(default_factory=list)

    @property
    def compras(self) -> list[LinhaLida]:
        return [l for l in self.linhas if l.valor_centavos > 0]

    @property
    def creditos(self) -> list[LinhaLida]:
        return [l for l in self.linhas if l.valor_centavos <= 0]


def extrair_texto(conteudo: bytes, senha: str) -> str:
    """Abre o PDF (com a senha, se tiver) e devolve o texto de todas as páginas."""
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    if not conteudo:
        raise ErroLeitura("O arquivo está vazio.")
    if len(conteudo) > TAMANHO_MAXIMO:
        raise ErroLeitura("O arquivo é grande demais para uma fatura (máximo de 5 MB).")
    if not conteudo.startswith(b"%PDF"):
        raise ErroLeitura("Esse arquivo não é um PDF. Baixe a fatura em PDF no app do banco.")
    try:
        leitor = PdfReader(io.BytesIO(conteudo))
        if leitor.is_encrypted:
            if not senha:
                raise ErroLeitura("Esse PDF tem senha. Digite a senha do arquivo.")
            if not leitor.decrypt(senha):
                raise ErroLeitura("A senha do arquivo não confere. Confira e tente de novo.")
        paginas = [p.extract_text() or "" for p in leitor.pages]
    except ErroLeitura:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError, OSError) as erro:
        raise ErroLeitura("Não deu para abrir esse PDF. Baixe a fatura de novo no app do banco.") from erro
    texto = "\n".join(paginas)
    if not texto.strip():
        raise ErroLeitura("Não encontrei texto nesse PDF. Ele precisa ser o arquivo do banco, não uma foto.")
    return texto


_VALOR = r"-?\s?(?:R\$\s?)?[\d.]*\d,\d{2}"
# 01/06/26 MP *MERCADOLIVRE - Parcela 5/10 669,90 0,00  (XP: valor em R$ e em US$)
# 01/06 LOJA 10,00  ou  01/06/2026 LOJA R$ 10,00         (outros bancos: um valor só)
_RE_LINHA = re.compile(
    rf"^\s*(\d{{2}})/(\d{{2}})(?:/(\d{{2}}|\d{{4}}))?\s+(.+?)\s+({_VALOR})(?:\s+({_VALOR}))?\s*$"
)
_RE_PARCELA = re.compile(
    r"\s*-?\s*\b(?:Parcela|Parc)\.?\s*(\d{1,2})\s*(?:/|de)\s*(\d{1,2})\s*$", re.IGNORECASE
)
_RE_VENCIMENTO = re.compile(
    r"(?:Data de vencimento|Vencimento|Vence em)\s*:?\s*(\d{2})/(\d{2})/(\d{4})", re.IGNORECASE
)
_RE_TOTAL = re.compile(
    r"(?:Valor total devido|Total da fatura|Total a pagar)\s*:?\s*(-?(?:R\$\s?)?[\d.]*\d,\d{2})", re.IGNORECASE
)
NAO_LEU = (
    "Não consegui ler as compras desse PDF. O formato desse banco ainda não é reconhecido; "
    "por enquanto, registre as compras pelo app."
)


def _centavos(texto: str) -> int:
    texto = texto.replace(" ", "").replace("R$", "")
    negativo = texto.startswith("-")
    try:
        valor = texto_para_centavos(texto.lstrip("-"))
    except ValorInvalido as erro:
        raise ValueError(texto) from erro
    return -valor if negativo else valor


_RE_INICIO = re.compile(r"^\s*\d{2}/\d{2}(?:/\d{2}(?!\d)|/\d{4})?(?![\d/])")
_RE_SO_DATA_LONGA = re.compile(r"^\s*\d{2}/\d{2}/\d{4}\s*$")
# Linhas de resumo e do boleto que têm data e valor, mas não são compras.
_RE_NAO_E_COMPRA = re.compile(
    r"\b(total|subtotal|saldo|resumo|pagamento|vencimento|limite|encargos|juros|m[íi]nimo)\b", re.IGNORECASE
)
_RE_FIM = re.compile(rf"{_VALOR}\s*$")


def _registros(texto: str):
    """Junta cada compra numa linha só. Conforme o PDF, a pypdf devolve a linha inteira
    ("01/06/26 LOJA 10,00 0,00") ou cada coluna numa linha separada; os dois funcionam."""
    linhas = [l.strip() for l in texto.splitlines() if l.strip()]
    i = 0
    while i < len(linhas):
        # Uma data completa sozinha numa linha (vencimento, fechamento) não começa uma compra:
        # nas faturas as compras vêm com o ano curto (01/06/26) ou sem ano (01/06).
        if not _RE_INICIO.match(linhas[i]) or _RE_SO_DATA_LONGA.match(linhas[i]):
            i += 1
            continue
        partes, j = [linhas[i]], i + 1
        while not _RE_FIM.search(" ".join(partes)) and j < len(linhas) and j - i < 6 and not _RE_INICIO.match(linhas[j]):
            partes.append(linhas[j])
            j += 1
        yield " ".join(partes)
        i = j


def interpretar(texto: str) -> FaturaLida:
    """Vencimento, total devido e cada linha de compra. Feito com a fatura do XP."""
    venc = _RE_VENCIMENTO.search(texto)
    if not venc:
        raise ErroLeitura(NAO_LEU)
    dia, mes, ano = (int(x) for x in venc.groups())
    vencimento = date(ano, mes, dia)
    total = _RE_TOTAL.search(texto)
    banco = "XP" if re.search(r"\bXP\b", texto) else ""
    lida = FaturaLida(banco, vencimento, _centavos(total.group(1)) if total else None)

    for bruta in _registros(texto):
        m = _RE_LINHA.match(bruta)
        if not m:
            continue  # cabeçalhos, subtotais, rodapés e telefones
        d, mm, aa, descricao, reais, _dolares = m.groups()
        try:
            if aa:
                ano_compra = int(aa) if len(aa) == 4 else 2000 + int(aa)
            else:  # sem o ano: o da compra é o do vencimento, ou o anterior se o mês passou dele
                ano_compra = vencimento.year - (1 if int(mm) > vencimento.month else 0)
            data = date(ano_compra, int(mm), int(d))
            valor = _centavos(reais)
        except ValueError:
            continue
        parcela = de = None
        p = _RE_PARCELA.search(descricao)
        if p:
            parcela, de = int(p.group(1)), int(p.group(2))
            descricao = descricao[: p.start()]
            if not 1 <= parcela <= de:
                parcela = de = None
        descricao = re.sub(r"\s+", " ", descricao).strip(" -")
        if valor > 0 and _RE_NAO_E_COMPRA.search(descricao):
            continue  # "Pagamento total", "Total da fatura anterior" e afins
        if descricao:
            lida.linhas.append(LinhaLida(data, descricao[:120], valor, parcela, de))

    if not lida.compras:
        raise ErroLeitura(NAO_LEU)
    return lida


interpretar_xp = interpretar  # nome antigo


def ler_fatura(conteudo: bytes, senha: str) -> FaturaLida:
    return interpretar(extrair_texto(conteudo, senha))
