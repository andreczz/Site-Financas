"""Gadgets do Início, no estilo da galeria de widgets do iPhone.

Cada gadget já vem com o seu tamanho: "p" (meia largura), "m" (largura toda) ou "g"
(largura toda, com mais informação). A pessoa escolhe na galeria quais quer e arrasta
para a posição. O Registro rápido fica sempre no topo e não entra aqui.

Layout salvo: {"gadgets": [id, ...]} na ordem da tela. Sem isso, vale o padrão.
"""

from dataclasses import dataclass

# id: (tipo do desenho, tamanho, nome, descrição na galeria)
CATALOGO = {
    "faturas": ("fatura", "m", "Resumo das faturas", "Todos os cartões, um por linha"),
    "faturas-detalhe": ("fatura", "g", "Faturas detalhadas", "Fechamento, vencimento e meta de cada cartão"),
    "vencimento": ("vencimentos", "p", "Próximo vencimento", "A próxima fatura a pagar"),
    "vencimentos": ("vencimentos", "m", "Próximos vencimentos", "As próximas 4 faturas a pagar"),
    "agenda": ("vencimentos", "g", "Agenda de vencimentos", "As próximas 8 faturas a pagar"),
    "parcelas-mes": ("futuras", "p", "Parcelas do próximo mês", "O que já está contratado para o mês que vem"),
    "parcelas": ("futuras", "m", "Parcelas futuras", "Os próximos 3 meses"),
    "parcelas-6": ("futuras", "g", "Parcelas futuras, 6 meses", "Os próximos 6 meses"),
}
GRUPOS = [("Faturas", "fatura"), ("Vencimentos", "vencimentos"), ("Parcelas", "futuras")]


@dataclass
class Gadget:
    id: str
    tipo: str  # desenho: "fatura", "vencimentos" ou "futuras"
    tamanho: str
    nome: str
    descricao: str = ""
    fatura: object = None  # FaturaDoCartao, no gadget de um cartão só
    sozinho: bool = False  # pequeno sem par na linha: ocupa a largura toda

    @property
    def nome_curto(self) -> str:
        """Para a barra de edição, que é estreita nos gadgets pequenos."""
        return f"@{self.fatura.cartao.apelido}" if self.fatura else self.nome


def catalogo(resumo) -> dict[str, Gadget]:
    """Todos os gadgets possíveis para esta pessoa, na ordem da galeria."""
    gadgets = {
        f"fatura-{f.cartao.pk}": Gadget(
            f"fatura-{f.cartao.pk}", "fatura", "p", f"Fatura @{f.cartao.apelido}", "Valor e meta deste cartão", fatura=f,
        )
        for f in resumo.faturas
    }
    for gid, (tipo, tamanho, nome, descricao) in CATALOGO.items():
        gadgets[gid] = Gadget(gid, tipo, tamanho, nome, descricao)
    return gadgets


def ids_padrao(resumo) -> list[str]:
    return [f"fatura-{f.cartao.pk}" for f in resumo.faturas] + ["vencimentos", "parcelas"]


@dataclass
class GrupoGaleria:
    titulo: str
    gadgets: list  # todos os do grupo, na ordem da galeria
    na_tela: set

    @property
    def todos_na_tela(self) -> bool:
        return all(g.id in self.na_tela for g in self.gadgets)


def montar_gadgets(resumo, layout) -> tuple[list[Gadget], list[GrupoGaleria]]:
    """(gadgets na tela, galeria com todos os gadgets por grupo; os que já estão na tela ficam com a vaga vazia)."""
    todos = catalogo(resumo)
    ordem_galeria = list(todos.values())
    salvos = layout.get("gadgets") if isinstance(layout, dict) else None
    ids = salvos if isinstance(salvos, list) else ids_padrao(resumo)
    na_tela = []
    for gid in ids:
        g = todos.pop(gid, None) if isinstance(gid, str) else None
        if g is not None:  # cartão apagado some sozinho
            na_tela.append(g)
    marcar_sozinhos(na_tela)
    ids_na_tela = {g.id for g in na_tela}
    galeria = [GrupoGaleria(titulo, [g for g in ordem_galeria if g.tipo == tipo], ids_na_tela) for titulo, tipo in GRUPOS]
    return na_tela, [grupo for grupo in galeria if grupo.gadgets]


def marcar_sozinhos(gadgets: list[Gadget]) -> None:
    """Um gadget pequeno que ficaria sozinho na linha passa a ocupar a largura toda."""
    i = 0
    while i < len(gadgets):
        g = gadgets[i]
        g.sozinho = False
        if g.tamanho == "p":
            proximo = gadgets[i + 1] if i + 1 < len(gadgets) else None
            if proximo is not None and proximo.tamanho == "p":
                proximo.sozinho = False
                i += 2
                continue
            g.sozinho = True
        i += 1


def validar_layout(dados, resumo) -> dict:
    """Confere o que a tela mandou: só gadgets que existem para esta pessoa, sem repetir."""
    existentes = catalogo(resumo)
    if not isinstance(dados, list) or len(dados) > len(existentes):
        raise ValueError("Layout inválido.")
    if any(not isinstance(g, str) or g not in existentes for g in dados) or len(set(dados)) != len(dados):
        raise ValueError("Layout inválido.")
    return {"gadgets": list(dados)}
