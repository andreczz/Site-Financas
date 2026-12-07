"""Bancos, cores e texturas dos cartões desenhados.

Só nomes e cores aproximadas, sem logotipos. Cada cor tem uma classe CSS
correspondente em static/css/base.css (.cor-<chave>); a página não usa
estilo embutido por causa da política de segurança.
"""

from dataclasses import dataclass

from nucleo.categorias import normalizar


@dataclass(frozen=True)
class Banco:
    chave: str
    nome: str
    textura: str = "lisa"


BANCOS = [
    Banco("nubank", "Nubank", "pontos"),
    Banco("itau", "Itaú"),
    Banco("bradesco", "Bradesco"),
    Banco("santander", "Santander"),
    Banco("bb", "Banco do Brasil"),
    Banco("caixa", "Caixa"),
    Banco("inter", "Inter"),
    Banco("c6", "C6 Bank", "linhas"),
    Banco("xp", "XP Investimentos", "linhas"),
    Banco("btg", "BTG Pactual"),
    Banco("mercadopago", "Mercado Pago"),
    Banco("picpay", "PicPay"),
    Banco("outro", "Outro"),
]
POR_CHAVE = {b.chave: b for b in BANCOS}
ESCOLHAS_BANCO = [(b.chave, b.nome) for b in BANCOS]

# Cores extras, para diferenciar cartões do mesmo banco.
CORES_EXTRAS = [
    ("grafite", "Grafite"),
    ("verde", "Verde"),
    ("azul", "Azul"),
    ("vinho", "Vinho"),
    ("laranja", "Laranja"),
    ("roxo", "Roxo"),
]
ESCOLHAS_COR = [("", "Cor do banco")] + CORES_EXTRAS

TEXTURAS = [("lisa", "Lisa"), ("linhas", "Linhas"), ("pontos", "Pontos")]

# Fundo claro pede texto escuro no cartão.
CORES_CLARAS = {"bb"}

_APELIDOS_DE_BANCO = {
    "nubank": "nubank", "nu": "nubank", "nu bank": "nubank", "itau": "itau", "bradesco": "bradesco",
    "santander": "santander", "banco do brasil": "bb", "bb": "bb", "caixa": "caixa",
    "caixa economica": "caixa", "inter": "inter", "banco inter": "inter", "c6": "c6", "c6 bank": "c6",
    "xp": "xp", "xp investimentos": "xp", "btg": "btg", "btg pactual": "btg",
    "mercado pago": "mercadopago", "mercadopago": "mercadopago", "picpay": "picpay",
}


def deduzir_banco(texto: str) -> str:
    """'Banco Inter' -> 'inter'. Sem correspondência -> 'outro'."""
    nome = normalizar(texto or "")
    if nome in _APELIDOS_DE_BANCO:
        return _APELIDOS_DE_BANCO[nome]
    for trecho, chave in sorted(_APELIDOS_DE_BANCO.items(), key=lambda par: -len(par[0])):
        if len(trecho) > 2 and trecho in nome:
            return chave
    return "outro"


def nome_do_banco(chave: str) -> str:
    banco = POR_CHAVE.get(chave)
    return banco.nome if banco and chave != "outro" else ""


def textura_padrao(chave: str) -> str:
    banco = POR_CHAVE.get(chave)
    return banco.textura if banco else "lisa"


def classes_visuais(banco: str, cor: str, textura: str) -> str:
    """Classes CSS do cartão desenhado: cor (própria ou do banco) e textura."""
    chave_cor = cor if cor in dict(CORES_EXTRAS) else (banco if banco in POR_CHAVE else "outro")
    textura = textura if textura in dict(TEXTURAS) else textura_padrao(banco)
    classes = f"cor-{chave_cor} tex-{textura}"
    if chave_cor in CORES_CLARAS:
        classes += " claro"
    return classes
