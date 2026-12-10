"""Gadgets do Início: quais aparecem, em que ordem e de que tamanho.

O Registro rápido fica sempre no topo e não entra aqui. Os outros a pessoa organiza:
cada cartão tem o seu gadget de fatura, além de Próximos vencimentos e Parcelas futuras.
O layout salvo é uma lista [{"id", "tamanho", "visivel"}]; cartões novos entram no fim
e os de cartões apagados somem sozinhos.
"""

from dataclasses import dataclass

TAMANHOS = ("p", "m", "g")  # pequeno (meia largura), médio e grande (largura toda)
VENCIMENTOS, FUTURAS = "vencimentos", "futuras"
NOMES = {VENCIMENTOS: "Próximos vencimentos", FUTURAS: "Parcelas futuras"}


@dataclass
class Gadget:
    id: str
    tipo: str  # "fatura", "vencimentos" ou "futuras"
    tamanho: str
    visivel: bool = True
    fatura: object = None  # FaturaDoCartao, nos gadgets de fatura
    sozinho: bool = False  # pequeno sem par na linha: ocupa a largura toda

    @property
    def nome_curto(self) -> str:
        return f"@{self.fatura.cartao.apelido}" if self.fatura else NOMES[self.tipo]

    @property
    def nome(self) -> str:
        return f"Fatura @{self.fatura.cartao.apelido}" if self.fatura else NOMES[self.tipo]


def gadgets_padrao(resumo) -> list[Gadget]:
    gadgets = [Gadget(f"fatura-{f.cartao.pk}", "fatura", "p", fatura=f) for f in resumo.faturas]
    gadgets += [Gadget(VENCIMENTOS, VENCIMENTOS, "m"), Gadget(FUTURAS, FUTURAS, "m")]
    return gadgets


def montar_gadgets(resumo, layout) -> list[Gadget]:
    """Aplica o layout salvo sobre os gadgets que existem hoje."""
    disponiveis = {g.id: g for g in gadgets_padrao(resumo)}
    ordem = []
    for item in layout if isinstance(layout, list) else []:
        g = disponiveis.pop(item.get("id"), None) if isinstance(item, dict) else None
        if g is None:
            continue  # cartão apagado ou item inválido
        if item.get("tamanho") in TAMANHOS:
            g.tamanho = item["tamanho"]
        g.visivel = item.get("visivel", True) is not False
        ordem.append(g)
    ordem += disponiveis.values()  # o que não estava no layout (cartão novo) vai para o fim
    marcar_sozinhos(ordem)
    return ordem


def marcar_sozinhos(gadgets: list[Gadget]) -> None:
    """Um gadget pequeno que ficaria sozinho na linha passa a ocupar a largura toda."""
    visiveis = [g for g in gadgets if g.visivel]
    i = 0
    while i < len(visiveis):
        g = visiveis[i]
        g.sozinho = False
        if g.tamanho == "p":
            proximo = visiveis[i + 1] if i + 1 < len(visiveis) else None
            if proximo is not None and proximo.tamanho == "p":
                proximo.sozinho = False
                i += 2
                continue
            g.sozinho = True
        i += 1


def validar_layout(dados, resumo) -> list[dict]:
    """Confere o layout enviado pela tela: só ids que existem, tamanhos válidos, sem repetição."""
    existentes = {g.id for g in gadgets_padrao(resumo)}
    if not isinstance(dados, list) or len(dados) > len(existentes):
        raise ValueError("Layout inválido.")
    vistos, layout = set(), []
    for item in dados:
        if not isinstance(item, dict):
            raise ValueError("Layout inválido.")
        gid, tamanho, visivel = item.get("id"), item.get("tamanho"), item.get("visivel")
        if gid not in existentes or gid in vistos or tamanho not in TAMANHOS or not isinstance(visivel, bool):
            raise ValueError("Layout inválido.")
        vistos.add(gid)
        layout.append({"id": gid, "tamanho": tamanho, "visivel": visivel})
    return layout
