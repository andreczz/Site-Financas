"""Indica qual item do menu inferior está ativo e para onde vai o "Voltar" das telas de conta."""

CARTOES = {"cartoes", "novo_cartao", "editar_cartao", "parcelas_em_andamento"}


def menu(request):
    rota = getattr(request, "resolver_match", None)
    if rota is None:
        return {"menu_ativo": ""}
    if rota.namespace == "faturas":
        return {"menu_ativo": "cartoes" if rota.url_name in CARTOES else "fatura"}
    if rota.url_name == "inicio":
        return {"menu_ativo": "inicio"}
    if rota.url_name in {"conta", "seguranca"} or request.path.startswith("/contas/"):
        return {"menu_ativo": "conta"}
    return {"menu_ativo": ""}


def voltar(request):
    """Destino do "Voltar" nas telas de conta (allauth), que não têm um destino próprio."""
    if not getattr(request, "user", None) or not request.user.is_authenticated:
        return {"voltar_conta": "/"}
    if request.path.startswith(("/contas/2fa/", "/contas/reauthenticate")):
        return {"voltar_conta": "/conta/seguranca/"}
    return {"voltar_conta": "/conta/"}
