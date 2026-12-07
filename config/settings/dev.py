"""Desenvolvimento: só no computador de quem programa. Nunca usar na internet."""

from pathlib import Path

from dotenv import load_dotenv

# Em desenvolvimento, as variáveis vêm do arquivo .env (que nunca vai para o GitHub).
load_dotenv(Path(__file__).resolve().parent.parent.parent / ".env")

from .base import *  # noqa: E402,F401,F403

DEBUG = True
ALLOWED_HOSTS = ["localhost", "127.0.0.1"]

# E-mails aparecem no terminal em vez de serem enviados.
MAILERS = {"default": {"BACKEND": "django.core.mail.backends.console.EmailBackend"}}

# Chaves de acesso exigem HTTPS; em desenvolvimento (localhost) liberamos sem.
MFA_WEBAUTHN_ALLOW_INSECURE_ORIGIN = True

# Em desenvolvimento, serve o CSS direto da pasta static/, sem precisar de collectstatic.
WHITENOISE_USE_FINDERS = True
WHITENOISE_AUTOREFRESH = True
