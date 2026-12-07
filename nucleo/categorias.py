"""Categorização automática por palavras-chave.

Primeira camada da interpretação: gratuita e local. Quando nenhuma palavra
é reconhecida, a compra fica como 'Não categorizado' (no futuro, só esses
casos serão enviados à IA).
"""

import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class Categoria:
    nome: str
    subcategoria: str | None = None

    def __str__(self) -> str:
        return f"{self.nome} — {self.subcategoria}" if self.subcategoria else self.nome


NAO_CATEGORIZADO = Categoria("Não categorizado")

_ALIM = "Alimentação"
_TRANSP = "Transporte"
_GAMES = "Games"

# palavra-chave (sem acento, minúscula) -> categoria
_PALAVRAS: dict[str, Categoria] = {}


def _registrar(categoria: Categoria, *palavras: str) -> None:
    for p in palavras:
        _PALAVRAS[p] = categoria


_registrar(Categoria(_ALIM, "Delivery"), "ifood", "rappi", "ze delivery", "delivery")
_registrar(
    Categoria(_ALIM, "Restaurantes"),
    "restaurante", "almoco", "jantar", "churrascaria", "pizzaria", "rodizio",
)
_registrar(
    Categoria(_ALIM, "Supermercado"),
    "mercado", "supermercado", "atacadao", "carrefour", "assai", "pao de acucar", "hortifruti",
)
_registrar(
    Categoria(_ALIM, "Lanches"),
    "lanche", "padaria", "cafe", "cafeteria", "mcdonalds", "mc donalds", "burger king", "sorvete",
)
_registrar(Categoria(_TRANSP, "Uber e 99"), "uber", "99app", "99 pop", "99pop", "taxi")
_registrar(
    Categoria(_TRANSP, "Combustível"),
    "posto", "gasolina", "combustivel", "etanol", "alcool", "diesel", "shell", "ipiranga",
)
_registrar(Categoria(_TRANSP, "Estacionamento"), "estacionamento", "zona azul", "valet")
_registrar(
    Categoria(_TRANSP, "Transporte público"),
    "metro", "onibus", "bilhete unico", "trem", "brt",
)
_registrar(
    Categoria(_GAMES, "Assinaturas de jogos"),
    "ps plus", "playstation plus", "game pass", "xbox game pass", "nintendo online",
)
_registrar(
    Categoria(_GAMES, "Consoles e acessórios"),
    "videogame", "video game", "console", "playstation", "ps5", "ps4", "xbox", "nintendo",
    "switch", "controle", "joystick",
)
_registrar(Categoria(_GAMES, "Jogos"), "jogo", "game", "steam", "epic games", "psn")
_registrar(
    Categoria("Assinaturas e serviços digitais"),
    "netflix", "spotify", "disney", "prime video", "amazon prime", "hbo", "youtube premium",
    "deezer", "icloud", "google one", "chatgpt", "assinatura",
)
_registrar(
    Categoria("Entretenimento e lazer"),
    "cinema", "show", "ingresso", "teatro", "parque", "museu", "balada",
    "bebida", "bebidas", "cerveja", "chopp", "chope", "drink", "drinks", "vinho", "bar",
)
_registrar(
    Categoria("Saúde"),
    "farmacia", "drogaria", "droga raia", "drogasil", "medico", "consulta", "exame",
    "dentista", "remedio", "hospital",
)
_registrar(
    Categoria("Academia e suplementação"),
    "academia", "smartfit", "smart fit", "whey", "suplemento", "creatina",
)
_registrar(Categoria("Educação"), "curso", "livro", "faculdade", "udemy", "escola", "alura")
_registrar(
    Categoria("Roupas e acessórios"),
    "roupa", "tenis", "camisa", "camiseta", "calca", "renner", "zara", "riachuelo", "cea",
)
_registrar(
    Categoria("Tecnologia e eletrônicos"),
    "celular", "notebook", "fone", "carregador", "kabum", "eletronico", "computador", "tablet",
)
_registrar(
    Categoria("Viagens"),
    "hotel", "passagem", "airbnb", "latam", "voo", "pousada", "booking",
)
_registrar(
    Categoria("Cuidados pessoais"),
    "salao", "barbeiro", "barbearia", "cabelo", "manicure", "perfume",
)
_registrar(Categoria("Presentes"), "presente")
_registrar(Categoria("Moradia"), "aluguel", "condominio", "conta de luz", "conta de agua")
_registrar(
    Categoria("Tarifas e encargos"),
    "tarifa", "anuidade", "juros", "iof", "multa", "encargo",
)

# Expressões mais longas primeiro: 'xbox game pass' vence 'xbox',
# 'zona azul' vence qualquer palavra isolada.
_ORDEM = sorted(_PALAVRAS, key=len, reverse=True)


def normalizar(texto: str) -> str:
    """Minúsculas, sem acentos e com espaços simples."""
    sem_acento = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    limpo = "".join(c if c.isalnum() else " " for c in sem_acento.lower())
    return " ".join(limpo.split())


def categorizar(descricao: str) -> Categoria:
    """Retorna a categoria da descrição ou NAO_CATEGORIZADO."""
    alvo = f" {normalizar(descricao)} "
    for palavra in _ORDEM:
        if f" {palavra} " in alvo:
            return _PALAVRAS[palavra]
    return NAO_CATEGORIZADO


def todas_as_categorias() -> list[Categoria]:
    """Lista de categorias conhecidas, em ordem alfabética, com 'Não categorizado' no fim."""
    unicas = sorted(set(_PALAVRAS.values()), key=lambda c: (c.nome, c.subcategoria or ""))
    return unicas + [NAO_CATEGORIZADO]


def categoria_por_texto(texto: str) -> Categoria | None:
    """'Alimentação — Delivery' -> Categoria('Alimentação', 'Delivery'); desconhecida -> None."""
    return next((c for c in todas_as_categorias() if str(c) == texto), None)
