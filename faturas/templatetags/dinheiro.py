from django import template

from nucleo.dinheiro import formatar_brl

register = template.Library()


@register.filter
def brl(centavos):
    """{{ valor|brl }} -> 'R$ 1.234,56'"""
    if centavos is None or centavos == "":
        return ""
    return formatar_brl(int(centavos))
