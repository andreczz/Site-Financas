"""Produção: o site publicado na internet. HTTPS obrigatório."""

import os

from .base import *  # noqa: F401,F403
from .base import ALLOWED_HOSTS, ImproperlyConfigured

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

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
