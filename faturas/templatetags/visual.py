"""Peças visuais usadas nos templates: símbolo, ícones, ícone da categoria e cor do cartão.

Tudo é SVG escrito aqui mesmo, sem arquivos externos e sem estilo embutido
(a política de segurança do site só aceita CSS vindo do próprio arquivo base.css).
"""

from django import template
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from nucleo.dinheiro import formatar_brl

from faturas.bancos import classes_visuais, deduzir_banco

register = template.Library()

SIMBOLO = (
    '<svg class="simbolo" viewBox="0 0 48 48" aria-hidden="true" focusable="false">'
    '<rect width="48" height="48" rx="12" fill="#1E6A55"/>'
    '<path d="M13 9.5H35V36L32.25 38.75 29.5 36 26.75 38.75 24 36 21.25 38.75 18.5 36 15.75 38.75 13 36Z" fill="#FFFFFF"/>'
    '<rect x="17" y="15" width="14" height="2.4" rx="1.2" fill="#17212B" opacity=".22"/>'
    '<rect x="15.5" y="20.5" width="17" height="7" rx="2" fill="#F6D44A"/>'
    '<rect x="18" y="23.1" width="9" height="1.9" rx=".95" fill="#17212B"/>'
    '<rect x="29" y="21.6" width="1.9" height="4.8" rx=".95" fill="#17212B"/>'
    '<rect x="17" y="31" width="9" height="2.4" rx="1.2" fill="#17212B" opacity=".22"/>'
    "</svg>"
)

# Traço 1.8 numa grade de 24. As versões "_cheio" marcam o item ativo do menu.
ICONES = {
    "inicio": '<path d="M4 10.5 12 4l8 6.5V19a1 1 0 0 1-1 1h-4.5v-5.5h-5V20H5a1 1 0 0 1-1-1z"/>',
    "inicio_cheio": '<path class="cheio" d="M4 10.5 12 4l8 6.5V19a1 1 0 0 1-1 1h-4.5v-5.5h-5V20H5a1 1 0 0 1-1-1z"/>',
    "fatura": '<path d="M6 3.5h12v17l-2-1.4-2 1.4-2-1.4-2 1.4-2-1.4-2 1.4z"/><path d="M9 8h6M9 11.5h6M9 15h3.5"/>',
    "fatura_cheio": '<path class="cheio" d="M6 3.5h12v17l-2-1.4-2 1.4-2-1.4-2 1.4-2-1.4-2 1.4z"/><path class="vazado" d="M9 8h6M9 11.5h6M9 15h3.5"/>',
    "cartoes": '<rect x="3" y="5.5" width="18" height="13" rx="2.5"/><path d="M3 10h18M6.5 14.5h4"/>',
    "cartoes_cheio": '<rect class="cheio" x="3" y="5.5" width="18" height="13" rx="2.5"/><path class="vazado" d="M3 10h18M6.5 14.5h4"/>',
    "conta": '<circle cx="12" cy="8.5" r="3.8"/><path d="M4.5 20c.8-3.8 3.8-5.8 7.5-5.8s6.7 2 7.5 5.8"/>',
    "conta_cheio": '<circle class="cheio" cx="12" cy="8.5" r="3.8"/><path class="cheio" d="M4.5 20c.8-3.8 3.8-5.8 7.5-5.8s6.7 2 7.5 5.8z"/>',
    "carro": '<path d="M5 16.5V12l1.8-4.2A2 2 0 0 1 8.6 6.5h6.8a2 2 0 0 1 1.8 1.3L19 12v4.5"/><path d="M4 16.5h16v1.5a1 1 0 0 1-1 1h-1.5a1 1 0 0 1-1-1v-1.5M7.5 16.5V18a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1M5 12h14"/>',
    "taca": '<path d="M7 4h10l-1 6a4 4 0 0 1-8 0zM12 14v6M8.5 20h7M7.4 7.5h9.2"/>',
    "talher": '<path d="M7 3.5v7a2 2 0 0 0 2 2v8M5 3.5v5M9 3.5v5M16.5 20.5V3.5c-2 1-3 3.5-3 6.5v3.5h3"/>',
    "controle": '<path d="M7.5 8h9a4 4 0 0 1 4 4.2l-.3 3.5a2.6 2.6 0 0 1-4.7 1.3L14 15h-4l-1.5 2a2.6 2.6 0 0 1-4.7-1.3l-.3-3.5A4 4 0 0 1 7.5 8z"/><path d="M8.5 10.5v3M7 12h3"/>',
    "carrinho": '<path d="M3.5 4.5h2.2l2 10.5h10l1.8-7.5H7"/><circle cx="9.5" cy="19" r="1.3"/><circle cx="16.5" cy="19" r="1.3"/>',
    "tela": '<rect x="3.5" y="5" width="17" height="11.5" rx="2"/><path d="M8.5 20h7M10.5 8.5v4.5l3.8-2.25z"/>',
    "saude": '<path d="M12 20s-7.5-4.4-7.5-10A4.2 4.2 0 0 1 12 7.6 4.2 4.2 0 0 1 19.5 10c0 5.6-7.5 10-7.5 10z"/><path d="M12 10.5v4M10 12.5h4"/>',
    "haltere": '<path d="M7 8v8M17 8v8M4.5 10v4M19.5 10v4M7 12h10"/>',
    "livro": '<path d="M5 5.5A1.5 1.5 0 0 1 6.5 4H19v13H6.5A1.5 1.5 0 0 0 5 18.5zM5 18.5A1.5 1.5 0 0 0 6.5 20H19"/>',
    "camiseta": '<path d="M9 4 4 6.5l1.5 4L8 9.5V20h8V9.5l2.5 1 1.5-4L15 4a3 3 0 0 1-6 0z"/>',
    "celular": '<rect x="7" y="3" width="10" height="18" rx="2.2"/><path d="M11 17.5h2"/>',
    "aviao": '<path d="M10.5 13.5 4 12l1-2 7 .5 4-5.5a1.6 1.6 0 0 1 2.4 2.1L14 12l.5 7-2 1-1.5-6.5"/>',
    "presente": '<rect x="4" y="9" width="16" height="11" rx="1.5"/><path d="M3.5 9h17M12 9v11M12 9c-2.5 0-4.5-1-4.5-2.7S9.5 4 12 9c2.5-5 4.5-4.4 4.5-2.7S14.5 9 12 9z"/>',
    "porcento": '<path d="M18 6 6 18"/><circle cx="7.5" cy="7.5" r="2"/><circle cx="16.5" cy="16.5" r="2"/>',
    "etiqueta": '<path d="M4 12.5V5a1 1 0 0 1 1-1h7.5L20 11.5 12.5 19z"/><circle cx="8.5" cy="8.5" r="1.2"/>',
    "cal_fecha": '<rect x="4" y="5.5" width="16" height="14.5" rx="2"/><path d="M4 10h16M8.5 3.5v4M15.5 3.5v4M9.5 15l2 2 3.5-3.5"/>',
    "cal_vence": '<rect x="4" y="5.5" width="16" height="14.5" rx="2"/><path d="M4 10h16M8.5 3.5v4M15.5 3.5v4M12 13v3.2l2 1.3"/>',
    "inicial": '<path d="M5 7.5h14v11H5z"/><path d="M8 4.5h8M12 10.5v5M9.5 13l2.5 2.5 2.5-2.5"/>',
    "credito": '<path d="M5 12a7 7 0 1 0 2.1-5"/><path d="M5 4.5V7.5h3"/><path d="M12 9v6M9.5 12.5 12 15l2.5-2.5"/>',
    "camadas": '<path d="m12 4 8.5 4.5L12 13 3.5 8.5z"/><path d="m3.5 12.5 8.5 4.5 8.5-4.5M3.5 16.5 12 21l8.5-4.5"/>',
    "fechar": '<path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/>',
    "calendario": '<rect x="3.5" y="5" width="17" height="15.5" rx="2.5"/><path d="M3.5 9.5h17M8 3v4M16 3v4M8 13h.01M12 13h.01M16 13h.01M8 16.5h.01M12 16.5h.01"/>',
    "check": '<circle cx="12" cy="12" r="9"/><path d="m8 12.3 2.8 2.7 5.2-5.5"/>',
    "seta_cima": '<path d="M12 19V5M6 11l6-6 6 6"/>',
    "arquivo": '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M12 18v-6M9.5 14.5 12 12l2.5 2.5"/>',
    "menos": '<path d="M6 12h12"/>',
    "seta_baixo": '<path d="M12 5v14M6 13l6 6 6-6"/>',
    "olho": '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/>',
    "olho_fechado": '<path d="M3.5 3.5l17 17"/><path d="M10.6 5.6A9.6 9.6 0 0 1 12 5.5c6 0 9.5 6.5 9.5 6.5a17 17 0 0 1-2.6 3.4M6.4 6.9C3.9 8.6 2.5 12 2.5 12S6 18.5 12 18.5c1.6 0 3-.4 4.2-1"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/>',
    "arrastar": '<circle cx="9" cy="6" r="1.2"/><circle cx="15" cy="6" r="1.2"/><circle cx="9" cy="12" r="1.2"/><circle cx="15" cy="12" r="1.2"/><circle cx="9" cy="18" r="1.2"/><circle cx="15" cy="18" r="1.2"/>',
    "seta_esq": '<path d="M15 5l-7 7 7 7"/>',
    "seta_dir": '<path d="M9 5l7 7-7 7"/>',
    "mais": '<path d="M12 5v14M5 12h14"/>',
    "lapis": '<path d="M5 19l1-4L16 5l3 3L9 18z"/><path d="m14 7 3 3"/>',
    "estrela": '<path d="m12 4 2.4 5 5.4.6-4 3.7 1.1 5.3L12 16l-4.9 2.6 1.1-5.3-4-3.7 5.4-.6z"/>',
    "paleta": '<path d="M12 3.5a8.5 8.5 0 1 0 0 17c1.2 0 1.8-.9 1.4-1.9-.5-1.2.3-2.6 1.7-2.6H17a3.5 3.5 0 0 0 3.5-3.5c0-5-3.8-9-8.5-9z"/><circle cx="7.5" cy="11" r="1"/><circle cx="10" cy="7.3" r="1"/><circle cx="14.5" cy="7.3" r="1"/>',
    "chevron": '<path d="m6 9 6 6 6-6"/>',
    "brilho": '<path d="M12 3.5v4M12 16.5v4M3.5 12h4M16.5 12h4M6 6l2.5 2.5M15.5 15.5 18 18M18 6l-2.5 2.5M8.5 15.5 6 18"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5M12 7.8v.2"/>',
    "alerta": '<circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5M12 16.2v.3"/>',
    "cadeado": '<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5M12 14.5v2"/>',
    "escudo": '<path d="M12 3.5 5 6v5.5c0 4.3 3 7.6 7 9 4-1.4 7-4.7 7-9V6z"/><path d="m9 12 2.2 2.2L15.5 10"/>',
    "chave": '<circle cx="7.5" cy="12" r="4"/><circle cx="7.5" cy="12" r="1.2"/><path d="M11.5 12H21M17 12v3.2M20 12v2.4"/>',
    "app_codigo": '<rect x="6.5" y="3" width="11" height="18" rx="2.2"/><path d="M10.5 18h3M9.5 9.5h1.5M13 9.5h1.5M9.5 13h1.5M13 13h1.5"/>',
    "rosto": '<path d="M4 8.5V6a2 2 0 0 1 2-2h2.5M15.5 4H18a2 2 0 0 1 2 2v2.5M20 15.5V18a2 2 0 0 1-2 2h-2.5M8.5 20H6a2 2 0 0 1-2-2v-2.5M9 9.5v1.5M15 9.5v1.5M12 9.5v3.5h-1M9.5 16a4 4 0 0 0 5 0"/>',
    "lista": '<path d="M9 7h11M9 12h11M9 17h11M4.5 7h.5M4.5 12h.5M4.5 17h.5"/>',
    "envelope": '<rect x="3.5" y="5.5" width="17" height="13" rx="2"/><path d="m4 7 8 6 8-6"/>',
    "aparelhos": '<rect x="3" y="5" width="13" height="10" rx="1.5"/><path d="M6.5 19h6M9.5 15v4"/><rect x="17" y="9" width="4.5" height="10" rx="1.2"/>',
    "sair": '<path d="M10 4.5H6A1.5 1.5 0 0 0 4.5 6v12A1.5 1.5 0 0 0 6 19.5h4M14 8l4 4-4 4M18 12H9.5"/>',
}

# Categoria (ou "Categoria/Subcategoria") -> ícone. A subcategoria tem prioridade.
ICONE_DA_CATEGORIA = {
    "Alimentação/Supermercado": "carrinho",
    "Alimentação": "talher",
    "Transporte": "carro",
    "Games": "controle",
    "Assinaturas e serviços digitais": "tela",
    "Entretenimento e lazer": "taca",
    "Saúde": "saude",
    "Academia e suplementação": "haltere",
    "Educação": "livro",
    "Roupas e acessórios": "camiseta",
    "Tecnologia e eletrônicos": "celular",
    "Viagens": "aviao",
    "Cuidados pessoais": "brilho",
    "Presentes": "presente",
    "Moradia": "inicio",
    "Tarifas e encargos": "porcento",
}


@register.simple_tag
def simbolo():
    return mark_safe(SIMBOLO)


@register.simple_tag
def icone(nome, classe="ic"):
    """{% icone "carro" %} ou {% icone "check" "ic ok" %}. Nome desconhecido não desenha nada."""
    desenho = ICONES.get(nome)
    if desenho is None:
        return ""
    return format_html(
        '<svg class="{}" viewBox="0 0 24 24" aria-hidden="true" focusable="false">{}</svg>',
        classe, mark_safe(desenho),
    )


@register.filter
def icone_categoria(categoria, subcategoria=""):
    """Nome do ícone para a categoria; 'etiqueta' quando não reconhecida."""
    return (
        ICONE_DA_CATEGORIA.get(f"{categoria}/{subcategoria}")
        or ICONE_DA_CATEGORIA.get(categoria)
        or "etiqueta"
    )


@register.filter
def estilo_cartao(cartao):
    """Classes de cor e textura do cartão desenhado (aceita cartão ou dicionário da prévia)."""
    def campo(nome):
        return (cartao.get(nome, "") if isinstance(cartao, dict) else getattr(cartao, nome, "")) or ""
    banco = campo("banco") or deduzir_banco(campo("instituicao"))
    return classes_visuais(banco, campo("cor"), campo("textura"))


@register.filter
def classe_cor(chave):
    """Classe da amostra de cor numa lista de opções."""
    return f"cor-{chave}"


@register.filter
def brl_numero(centavos):
    """'R$ 1.234,56' sem o 'R$', para quando o símbolo é desenhado à parte."""
    if centavos is None or centavos == "":
        return ""
    texto = formatar_brl(int(centavos))
    return texto.replace("R$ ", "", 1)
