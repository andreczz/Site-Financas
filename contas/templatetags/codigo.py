"""Quanto falta para o código de confirmação de e-mail expirar."""

import time

from allauth.account import app_settings
from allauth.account.internal.flows.email_verification_by_code import EMAIL_VERIFICATION_CODE_SESSION_KEY
from django import template

register = template.Library()


@register.simple_tag(takes_context=True)
def segundos_para_expirar(context):
    """Segundos que faltam, ou None quando a página não é a do código de cadastro."""
    request = context.get("request")
    estado = request.session.get(EMAIL_VERIFICATION_CODE_SESSION_KEY) if request else None
    if not estado or "at" not in estado:
        return None
    falta = app_settings.EMAIL_VERIFICATION_BY_CODE_TIMEOUT - (time.time() - estado["at"])
    return max(0, int(falta))


@register.filter
def minutos(segundos):
    """905 -> '15:05'."""
    segundos = int(segundos or 0)
    return f"{segundos // 60}:{segundos % 60:02d}"


@register.filter
def tem_nao_verificado(emails):
    """Algum dos e-mails da conta ainda não foi verificado?"""
    return any(not e.verified for e in emails)


_APARELHOS = [
    ("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Windows", "Windows"),
    ("Macintosh", "Mac"), ("Mac OS X", "Mac"), ("CrOS", "Chromebook"), ("Linux", "Linux"),
]
_NAVEGADORES = [  # a ordem importa: o Chrome também diz "Safari", o Edge também diz "Chrome"
    ("EdgiOS", "Edge"), ("Edg/", "Edge"), ("OPR/", "Opera"), ("SamsungBrowser", "Samsung Internet"),
    ("CriOS", "Chrome"), ("FxiOS", "Firefox"), ("Firefox/", "Firefox"), ("Chrome/", "Chrome"),
    ("Safari/", "Safari"),
]


@register.filter
def aparelho(user_agent):
    """'Mozilla/5.0 (iPhone; ...) ... Safari/604.1' -> 'iPhone · Safari'."""
    ua = user_agent or ""
    sistema = next((nome for marca, nome in _APARELHOS if marca in ua), "Aparelho desconhecido")
    navegador = next((nome for marca, nome in _NAVEGADORES if marca in ua), "")
    return f"{sistema} · {navegador}" if navegador else sistema
