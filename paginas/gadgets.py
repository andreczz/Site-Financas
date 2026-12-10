"""Gadgets do Início, no estilo da galeria de widgets do iPhone.

Cada gadget já vem com o seu tamanho: "p" (meia largura), "m" (largura toda) ou "g"
(largura toda, com mais informação). A pessoa escolhe na galeria quais quer e arrasta
para a posição. O Registro rápido fica sempre no topo e não entra aqui.

Layout salvo: {"gadgets": [{"id", "col"}, ...]} na ordem da tela. "col" (1 = esquerda,
2 = direita) só vale para os pequenos; sem ela, o pequeno ocupa o próximo espaço livre.
Os outros gadgets nunca voltam para preencher um espaço deixado para trás, então um
pequeno à direita pode deixar a esquerda vazia, como no iPhone. Sem layout, vale o padrão.
"""

from dataclasses import dataclass

# id: (tipo do desenho, tamanho, nome na galeria, descrição, de qual cartão: "todos" ou None)
CATALOGO = {
    "faturas": ("fatura", "m", "Resumo das faturas", "Todos os cartões, um por linha", "todos"),
    "faturas-detalhe": ("fatura", "g", "Faturas detalhadas", "Fechamento, vencimento e meta de cada cartão", "todos"),
    "vencimento": ("vencimentos", "p", "Próximo vencimento", "A próxima fatura a pagar", None),
    "vencimentos": ("vencimentos", "m", "Próximos vencimentos", "As próximas 4 faturas a pagar", None),
    "agenda": ("vencimentos", "g", "Agenda de vencimentos", "As próximas 8 faturas a pagar", None),
    # Parcelas de todos os cartões juntos, com quanto é de cada cartão em cada mês.
    "parcelas-todos-mes": ("futuras", "p", "Parcelas do próximo mês", "Somando todos os cartões", "todos"),
    "parcelas-todos": ("futuras", "m", "Parcelas futuras", "Os próximos 3 meses, com o valor de cada cartão", "todos"),
    "parcelas-todos-6": ("futuras", "g", "Parcelas futuras, 6 meses", "Os próximos 6 meses, com o valor de cada cartão", "todos"),
}
# Parcelas futuras: um conjunto por cartão. id: "<prefixo>-<id do cartão>".
PARCELAS = {
    "parcelas-mes": ("p", "Parcelas do próximo mês", "O que já está contratado para o mês que vem"),
    "parcelas": ("m", "Parcelas futuras", "Os próximos 3 meses"),
    "parcelas-6": ("g", "Parcelas futuras, 6 meses", "Os próximos 6 meses"),
}
GRUPOS = [("Faturas", "fatura"), ("Vencimentos", "vencimentos"), ("Parcelas futuras", "futuras")]


@dataclass
class Gadget:
    id: str
    tipo: str  # desenho: "fatura", "vencimentos" ou "futuras"
    tamanho: str
    nome: str
    descricao: str = ""
    fatura: object = None  # FaturaDoCartao, no gadget de um cartão só
    col: int | None = None  # 1 ou 2: lado escolhido para um gadget pequeno
    rotulo: str = ""  # nome na galeria, sem o cartão (o cartão é escolhido nos botões)
    chave_cartao: str | None = None  # botão da galeria: "todos", o id do cartão ou None

    @property
    def nome_curto(self) -> str:
        """Para a barra de edição, que é estreita nos gadgets pequenos."""
        return f"@{self.fatura.cartao.apelido}" if self.tipo == "fatura" and self.fatura else self.nome


def catalogo(resumo) -> dict[str, Gadget]:
    """Todos os gadgets possíveis para esta pessoa, na ordem da galeria."""
    gadgets = {
        f"fatura-{f.cartao.pk}": Gadget(
            f"fatura-{f.cartao.pk}", "fatura", "p", f"Fatura @{f.cartao.apelido}", "Valor e meta deste cartão", fatura=f,
            rotulo="Fatura do cartão", chave_cartao=str(f.cartao.pk),
        )
        for f in resumo.faturas
    }
    for gid, (tipo, tamanho, nome, descricao, chave) in CATALOGO.items():
        completo = f"{nome}, todos os cartões" if chave == "todos" and tipo == "futuras" else nome
        gadgets[gid] = Gadget(gid, tipo, tamanho, completo, descricao, rotulo=nome, chave_cartao=chave)
    for f in resumo.faturas:
        for prefixo, (tamanho, nome, descricao) in PARCELAS.items():
            gid = f"{prefixo}-{f.cartao.pk}"
            gadgets[gid] = Gadget(
                gid, "futuras", tamanho, f"{nome} @{f.cartao.apelido}", descricao, fatura=f,
                rotulo=nome, chave_cartao=str(f.cartao.pk),
            )
    return gadgets


def _trocar_antigos(itens, resumo) -> list:
    """Layouts salvos antes das parcelas por cartão: o widget único vira um por cartão."""
    novos = []
    for item in itens:
        gid = item if isinstance(item, str) else item.get("id") if isinstance(item, dict) else None
        if gid in PARCELAS:
            novos += [{"id": f"{gid}-{f.cartao.pk}"} for f in resumo.faturas]
        else:
            novos.append(item)
    return novos


def ids_padrao(resumo) -> list[str]:
    return (
        [f"fatura-{f.cartao.pk}" for f in resumo.faturas] + ["vencimentos"]
        + [f"parcelas-{f.cartao.pk}" for f in resumo.faturas]
    )


@dataclass
class GrupoGaleria:
    titulo: str
    gadgets: list  # todos os do grupo, na ordem da galeria
    na_tela: set
    opcoes: list  # botões de cartão: [(chave, texto, cartão ou None)]; vazio = não depende de cartão

    @property
    def todos_na_tela(self) -> bool:
        return all(g.id in self.na_tela for g in self.gadgets)


def _opcoes(gadgets, resumo) -> list:
    chaves = {g.chave_cartao for g in gadgets}
    opcoes = [("todos", "Todos", None)] if "todos" in chaves else []
    opcoes += [(str(f.cartao.pk), f"@{f.cartao.apelido}", f.cartao) for f in resumo.faturas if str(f.cartao.pk) in chaves]
    return opcoes


def montar_gadgets(resumo, layout) -> tuple[list[Gadget], list[GrupoGaleria]]:
    """(gadgets na tela, galeria com todos os gadgets por grupo; os que já estão na tela ficam com a vaga vazia)."""
    todos = catalogo(resumo)
    ordem_galeria = list(todos.values())
    salvos = layout.get("gadgets") if isinstance(layout, dict) else None
    itens = _trocar_antigos(salvos, resumo) if isinstance(salvos, list) else ids_padrao(resumo)
    na_tela = []
    for item in itens:
        gid, col = (item, None) if isinstance(item, str) else (
            (item.get("id"), item.get("col")) if isinstance(item, dict) else (None, None)
        )
        g = todos.pop(gid, None) if isinstance(gid, str) else None
        if g is not None:  # cartão apagado some sozinho
            g.col = col if g.tamanho == "p" and col in (1, 2) else None
            na_tela.append(g)
    ids_na_tela = {g.id for g in na_tela}
    galeria = []
    for titulo, tipo in GRUPOS:
        do_grupo = sorted((g for g in ordem_galeria if g.tipo == tipo), key=lambda g: "pmg".index(g.tamanho))
        galeria.append(GrupoGaleria(titulo, do_grupo, ids_na_tela, _opcoes(do_grupo, resumo)))
    return na_tela, [grupo for grupo in galeria if grupo.gadgets]


def validar_layout(dados, resumo) -> dict:
    """Confere o que a tela mandou: só gadgets que existem para esta pessoa, sem repetir,
    e lado (col) só em gadget pequeno."""
    existentes = catalogo(resumo)
    if not isinstance(dados, list) or len(dados) > len(existentes):
        raise ValueError("Layout inválido.")
    vistos, layout = set(), []
    for item in dados:
        if not isinstance(item, dict) or set(item) - {"id", "col"}:
            raise ValueError("Layout inválido.")
        gid, col = item.get("id"), item.get("col")
        if not isinstance(gid, str) or gid not in existentes or gid in vistos:
            raise ValueError("Layout inválido.")
        if col is not None and (existentes[gid].tamanho != "p" or col not in (1, 2) or isinstance(col, bool)):
            raise ValueError("Layout inválido.")
        vistos.add(gid)
        layout.append({"id": gid, "col": col} if col else {"id": gid})
    return {"gadgets": layout}
