"""Indica qual item do menu inferior está ativo, a partir da página aberta."""

CARTOES = {"cartoes", "novo_cartao", "editar_cartao"}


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
