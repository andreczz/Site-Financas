"""Produção: o site publicado na internet. HTTPS obrigatório."""

import os

from .base import *  # noqa: F401,F403
from .base import ALLOWED_HOSTS, CSRF_TRUSTED_ORIGINS, DATABASES, ImproperlyConfigured, variavel_obrigatoria

DEBUG = False

SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

# HSTS: o navegador passa a recusar a versão sem HTTPS por 1 ano.
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = False  # só ativar com domínio próprio e decisão consciente
# O aviso W021 do Django é sobre esse preload; desligado de propósito (ver acima).
SILENCED_SYSTEM_CHECKS = ["security.W021"]

# A maioria das hospedagens recebe o HTTPS num proxy e repassa ao Django.
# Só ative se a hospedagem SEMPRE definir esse header; senão, alguém poderia forjá-lo.
if os.environ.get("DJANGO_ATRAS_DE_PROXY_HTTPS") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# IP real de quem acessa, usado no limite de tentativas de login.
# Atrás de um proxy, todo acesso parece vir do mesmo endereço; sem isto, poucas senhas
# erradas de uma pessoa bloqueariam o login de todas. Use só um cabeçalho que a
# hospedagem SEMPRE sobrescreve (no Render: True-Client-IP). Nunca X-Forwarded-For.
ALLAUTH_TRUSTED_CLIENT_IP_HEADER = os.environ.get("DJANGO_CABECALHO_IP_CLIENTE") or None

# Neon com "pooling" (endereço com "-pooler"): o intermediário de conexões não
# aceita cursores do lado do servidor, então o Django não deve usá-los.
if "-pooler." in (DATABASES["default"].get("HOST") or ""):
    DATABASES["default"]["DISABLE_SERVER_SIDE_CURSORS"] = True

# O Render informa o endereço do site; ele entra sozinho na lista de endereços aceitos.
_endereco_render = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "").strip()
if _endereco_render and _endereco_render not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(_endereco_render)
    CSRF_TRUSTED_ORIGINS.append(f"https://{_endereco_render}")

# E-mail de verdade (confirmação de cadastro, recuperação de senha).
# Enviado pela API do Brevo (HTTPS). A hospedagem gratuita bloqueia as portas de SMTP.
MAILERS = {
    "default": {
        "BACKEND": "anymail.backends.brevo.EmailBackend",
        "OPTIONS": {"api_key": variavel_obrigatoria("BREVO_API_KEY")},
    }
}
ACCOUNT_DEFAULT_HTTP_PROTOCOL = "https"  # links nos e-mails sempre com https

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

if not ALLOWED_HOSTS:
    raise ImproperlyConfigured("Defina DJANGO_ALLOWED_HOSTS com o domínio do site.")
