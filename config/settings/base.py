"""Configurações comuns a todos os ambientes.

Regra deste projeto: nada sensível fica no código. Chave secreta, endereço
do banco e domínios permitidos vêm de variáveis de ambiente. Se algo
obrigatório faltar, o site se recusa a iniciar, em vez de rodar inseguro.
"""

import os
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from django.utils.csp import CSP

BASE_DIR = Path(__file__).resolve().parent.parent.parent


def variavel_obrigatoria(nome: str) -> str:
    valor = os.environ.get(nome, "").strip()
    if not valor:
        raise ImproperlyConfigured(f"A variável de ambiente {nome} é obrigatória.")
    return valor


def lista_do_ambiente(nome: str, padrao: str = "") -> list[str]:
    return [item.strip() for item in os.environ.get(nome, padrao).split(",") if item.strip()]


SECRET_KEY = variavel_obrigatoria("DJANGO_SECRET_KEY")
DEBUG = False
ALLOWED_HOSTS = lista_do_ambiente("DJANGO_ALLOWED_HOSTS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",  # usado pelas telas de chaves de acesso do allauth
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.mfa",
    "allauth.usersessions",
    "contas",
    "faturas",
    "paginas",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "allauth.usersessions.middleware.UserSessionsMiddleware",
    "paginas.middleware.PaginasSemCache",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "django.template.context_processors.csp",
                "contas.contexto.seguranca",
                "paginas.contexto.menu",
                "paginas.contexto.voltar",
            ],
        },
    },
]

# ---------- Banco de dados (PostgreSQL) ----------
DATABASES = {
    "default": dj_database_url.parse(
        variavel_obrigatoria("DATABASE_URL"),
        conn_max_age=60,
        conn_health_checks=True,
    )
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Cache no próprio PostgreSQL: o limite de tentativas de login precisa ser
# compartilhado entre todos os processos do servidor. Sem serviço extra para manter.
# A tabela é criada com: python manage.py createcachetable
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "cache_do_site",
    }
}

# ---------- Senhas ----------
# Argon2id: algoritmo recomendado atualmente para guardar senhas.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.Argon2PasswordHasher"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "contas.validadores.TamanhoMinimoValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "contas.validadores.SimboloValidator"},
    {"NAME": "contas.validadores.SoNumerosValidator"},
    {"NAME": "contas.validadores.ParecidaComEmailValidator"},
    {"NAME": "contas.validadores.SenhaComumValidator"},
]

# ---------- Contas (django-allauth) ----------
AUTH_USER_MODEL = "contas.Usuario"
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]
LOGIN_URL = "account_login"
LOGIN_REDIRECT_URL = "inicio"
ACCOUNT_LOGOUT_REDIRECT_URL = "inicio"

ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_USER_MODEL_USERNAME_FIELD = None  # o modelo de usuário não tem nome de usuário
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]
ACCOUNT_UNIQUE_EMAIL = True
# Só entra quem confirmou o e-mail. Confirmação por código de 6 caracteres:
# mais prático no celular do que clicar em link.
ACCOUNT_EMAIL_VERIFICATION = "mandatory"
ACCOUNT_FORMS = {
    "login": "contas.forms.EntrarForm",
    "signup": "contas.forms.CadastroForm",
    "change_password": "contas.forms.TrocarSenhaForm",
    "reset_password": "contas.forms.RedefinirSenhaForm",
    "reset_password_from_key": "contas.forms.NovaSenhaForm",
    "add_email": "contas.forms.AdicionarEmailForm",
    "confirm_email_verification_code": "contas.forms.ConfirmarCodigoForm",
    "reauthenticate": "contas.forms.ReautenticarForm",
}
MFA_FORMS = {  # só tiram os dois-pontos dos rótulos
    "activate_totp": "contas.forms.AtivarAutenticadorForm",
    "authenticate": "contas.forms.CodigoDoisFatoresForm",
    "reauthenticate": "contas.forms.ReautenticarDoisFatoresForm",
}
ACCOUNT_EMAIL_VERIFICATION_BY_CODE_ENABLED = True
ACCOUNT_EMAIL_VERIFICATION_BY_CODE_TIMEOUT = 15 * 60  # mostrado na tela como contagem regressiva
ACCOUNT_EMAIL_VERIFICATION_SUPPORTS_RESEND = True  # até 2 novos envios do código
# Não revela se um e-mail já tem conta (evita descobrir quem usa o site).
ACCOUNT_PREVENT_ENUMERATION = True
# Avisa por e-mail quando a senha ou o e-mail da conta mudam.
ACCOUNT_EMAIL_NOTIFICATIONS = True
ACCOUNT_EMAIL_SUBJECT_PREFIX = "[Site Finanças] "
ACCOUNT_LOGOUT_ON_GET = False  # sair exige um clique em botão (protege contra CSRF)
# Recuperação de senha: link de uso único que expira em 1 hora.
PASSWORD_RESET_TIMEOUT = 60 * 60
# Limites de tentativas (por IP e por conta), aplicados pelo allauth.
ACCOUNT_RATE_LIMITS = {
    "login_failed": "10/m/ip,5/5m/key",
    "signup": "20/m/ip",
    "reset_password": "20/m/ip,5/m/key",
    "reset_password_from_key": "20/m/ip",
    "confirm_email": "1/3m/key",
    "change_password": "5/m/user",
}

# ---------- Dois fatores e chaves de acesso ----------
MFA_SUPPORTED_TYPES = ["totp", "recovery_codes", "webauthn"]
MFA_PASSKEY_LOGIN_ENABLED = True   # entrar com Face ID / digital / PIN do aparelho
MFA_PASSKEY_SIGNUP_ENABLED = True  # criar conta direto com chave de acesso
MFA_TOTP_ISSUER = "Site Finanças"
MFA_WEBAUTHN_USER_VERIFICATION = "required"  # exige biometria/PIN, não só "ter o aparelho"

# ---------- Login social ----------
# Cada provedor só é ativado quando as credenciais existem nas variáveis de ambiente.
SOCIALACCOUNT_PROVIDERS: dict = {}
SOCIALACCOUNT_LOGIN_ON_GET = False  # o login social começa por um POST (protege contra CSRF)
SOCIALACCOUNT_EMAIL_AUTHENTICATION = False  # não junta contas só porque o e-mail é igual

if os.environ.get("GOOGLE_CLIENT_ID") and os.environ.get("GOOGLE_CLIENT_SECRET"):
    INSTALLED_APPS.append("allauth.socialaccount.providers.google")
    SOCIALACCOUNT_PROVIDERS["google"] = {
        "APPS": [{
            "client_id": os.environ["GOOGLE_CLIENT_ID"],
            "secret": os.environ["GOOGLE_CLIENT_SECRET"],
        }],
        "SCOPE": ["openid", "email"],  # só o necessário: nada de nome, foto ou contatos
        "OAUTH_PKCE_ENABLED": True,
    }

_APPLE = ["APPLE_SERVICE_ID", "APPLE_KEY_ID", "APPLE_TEAM_ID", "APPLE_PRIVATE_KEY"]
if all(os.environ.get(nome) for nome in _APPLE):
    INSTALLED_APPS.append("allauth.socialaccount.providers.apple")
    SOCIALACCOUNT_PROVIDERS["apple"] = {
        "APPS": [{
            "client_id": os.environ["APPLE_SERVICE_ID"],
            "secret": os.environ["APPLE_KEY_ID"],
            "key": os.environ["APPLE_TEAM_ID"],
            "settings": {"certificate_key": os.environ["APPLE_PRIVATE_KEY"]},
        }],
        "SCOPE": ["email"],
    }

# ---------- E-mail ----------
DEFAULT_FROM_EMAIL = os.environ.get("DJANGO_EMAIL_REMETENTE", "Site Finanças <nao-responda@localhost>")
SERVER_EMAIL = DEFAULT_FROM_EMAIL

# E-mail mostrado na política de privacidade para pedidos sobre dados pessoais (LGPD).
CONTATO_PRIVACIDADE = os.environ.get("DJANGO_CONTATO_PRIVACIDADE", "").strip()

# ---------- Idioma e fuso ----------
LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True  # datas guardadas em UTC, exibidas no horário de Brasília

# ---------- Arquivos estáticos ----------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]

# ---------- Cookies e sessão ----------
# Arquivos enviados ficam só na memória (a fatura em PDF tem até 5 MB e nunca vai para o disco).
FILE_UPLOAD_HANDLERS = ["django.core.files.uploadhandler.MemoryFileUploadHandler"]
FILE_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 7 * 1024 * 1024

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14  # 14 dias
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_TRUSTED_ORIGINS = lista_do_ambiente("DJANGO_CSRF_TRUSTED_ORIGINS")

# ---------- Headers de segurança ----------
X_FRAME_OPTIONS = "DENY"  # impede o site de ser embutido em outro (clickjacking)
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"

# CSP: só carrega scripts, estilos e imagens do próprio site.
# Scripts embutidos na página só rodam com o 'nonce' gerado a cada acesso.
SECURE_CSP = {
    "default-src": [CSP.SELF],
    "script-src": [CSP.SELF, CSP.NONCE],
    "style-src": [CSP.SELF],
    "img-src": [CSP.SELF, "data:"],
    "font-src": [CSP.SELF],
    "connect-src": [CSP.SELF],
    "object-src": [CSP.NONE],
    "base-uri": [CSP.SELF],
    "form-action": [CSP.SELF],
    "frame-ancestors": [CSP.NONE],
}

# ---------- Logs ----------
# Só no console (a hospedagem guarda). Nunca registrar senhas, tokens ou valores pessoais.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"simples": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "simples"}},
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {"django.security": {"handlers": ["console"], "level": "WARNING", "propagate": False}},
}
