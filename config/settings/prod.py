"""Produção: o site publicado na internet. HTTPS obrigatório."""

import os

from .base import *  # noqa: F401,F403
from .base import ALLOWED_HOSTS, ImproperlyConfigured, variavel_obrigatoria

DEBUG = False

if not ALLOWED_HOSTS:
    raise ImproperlyConfigured("Defina DJANGO_ALLOWED_HOSTS com o domínio do site.")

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

# E-mail de verdade (confirmação de cadastro, recuperação de senha). Sempre com TLS.
MAILERS = {
    "default": {
        "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
        "OPTIONS": {
            "host": variavel_obrigatoria("DJANGO_EMAIL_HOST"),
            "port": int(os.environ.get("DJANGO_EMAIL_PORT", "587")),
            "username": variavel_obrigatoria("DJANGO_EMAIL_USUARIO"),
            "password": variavel_obrigatoria("DJANGO_EMAIL_SENHA"),
            "use_tls": True,
            "timeout": 10,
        },
    }
}
ACCOUNT_DEFAULT_HTTP_PROTOCOL = "https"  # links nos e-mails sempre com https

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
