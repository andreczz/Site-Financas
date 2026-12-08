"""Testes da base do site: headers de segurança e configurações de produção."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent


@pytest.mark.django_db
def test_pagina_inicial_responde(client):
    resposta = client.get("/")
    assert resposta.status_code == 200
    assert "Site Finanças" in resposta.content.decode()


@pytest.mark.django_db
def test_headers_de_seguranca(client):
    h = client.get("/").headers
    assert h["X-Frame-Options"] == "DENY"
    assert h["X-Content-Type-Options"] == "nosniff"
    assert h["Referrer-Policy"] == "same-origin"
    assert h["Cross-Origin-Opener-Policy"] == "same-origin"
    csp = h["Content-Security-Policy"]
    assert "default-src 'self'" in csp
    assert "object-src 'none'" in csp
    assert "frame-ancestors 'none'" in csp
    assert "unsafe-inline" not in csp


@pytest.mark.django_db
def test_saude_ok(client):
    resposta = client.get("/saude/")
    assert resposta.status_code == 200
    assert resposta.json() == {"status": "ok", "versao": "local"}
    assert "no-cache" in resposta.headers["Cache-Control"]


def test_saude_so_aceita_get(client):
    assert client.post("/saude/").status_code == 405


def _rodar_manage(args, ambiente):
    return subprocess.run(
        [sys.executable, "manage.py", *args],
        cwd=RAIZ, env=ambiente, capture_output=True, text=True,
    )


def _ambiente_producao(**extras):
    ambiente = {
        "PATH": os.environ["PATH"],
        "DJANGO_SETTINGS_MODULE": "config.settings.prod",
        "DJANGO_SECRET_KEY": "x" * 60 + "chave-de-teste-apenas-1234567890",
        "DATABASE_URL": os.environ.get(
            "DATABASE_URL", "postgres://financas:dev-local-apenas@localhost:5432/financas"
        ),
        "DJANGO_ALLOWED_HOSTS": "exemplo.com",
        "BREVO_API_KEY": "chave-de-teste",
    }
    ambiente.update(extras)
    return ambiente


def test_producao_passa_na_checagem_de_seguranca_do_django():
    resultado = _rodar_manage(["check", "--deploy", "--fail-level", "WARNING"], _ambiente_producao())
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr


def test_producao_nao_inicia_sem_chave_secreta():
    ambiente = _ambiente_producao()
    del ambiente["DJANGO_SECRET_KEY"]
    resultado = _rodar_manage(["check"], ambiente)
    assert resultado.returncode != 0
    assert "DJANGO_SECRET_KEY" in resultado.stderr


def test_producao_nao_inicia_sem_dominio():
    resultado = _rodar_manage(["check"], _ambiente_producao(DJANGO_ALLOWED_HOSTS=""))
    assert resultado.returncode != 0
    assert "DJANGO_ALLOWED_HOSTS" in resultado.stderr


def _config_de_producao(ambiente, expressao):
    codigo = f"from django.conf import settings as s; print({expressao})"
    resultado = _rodar_manage(["shell", "-c", codigo], ambiente)
    resultado.stdout = (resultado.stdout.strip().splitlines() or [""])[-1]
    return resultado


def test_producao_nao_inicia_sem_chave_do_brevo():
    ambiente = _ambiente_producao()
    del ambiente["BREVO_API_KEY"]
    resultado = _rodar_manage(["check"], ambiente)
    assert resultado.returncode != 0
    assert "BREVO_API_KEY" in resultado.stderr


def test_producao_envia_email_pela_api_do_brevo():
    resultado = _config_de_producao(_ambiente_producao(), "s.MAILERS['default']['BACKEND']")
    assert resultado.stdout.strip() == "anymail.backends.brevo.EmailBackend", resultado.stderr


def test_endereco_do_render_entra_nos_enderecos_aceitos():
    ambiente = _ambiente_producao(DJANGO_ALLOWED_HOSTS="", RENDER_EXTERNAL_HOSTNAME="site-financas.onrender.com")
    resultado = _config_de_producao(ambiente, "s.ALLOWED_HOSTS, s.CSRF_TRUSTED_ORIGINS")
    assert "site-financas.onrender.com" in resultado.stdout, resultado.stderr
    assert "https://site-financas.onrender.com" in resultado.stdout


def test_ip_do_cliente_so_vem_do_cabecalho_configurado():
    sem = _config_de_producao(_ambiente_producao(), "s.ALLAUTH_TRUSTED_CLIENT_IP_HEADER")
    com = _config_de_producao(
        _ambiente_producao(DJANGO_CABECALHO_IP_CLIENTE="True-Client-IP"), "s.ALLAUTH_TRUSTED_CLIENT_IP_HEADER"
    )
    assert sem.stdout.strip() == "None"
    assert com.stdout.strip() == "True-Client-IP"


def test_banco_com_pooling_desliga_cursores_no_servidor():
    url = "postgres://u:s@ep-teste-pooler.us-east-1.aws.neon.tech/banco?sslmode=require"
    resultado = _config_de_producao(
        _ambiente_producao(DATABASE_URL=url), "s.DATABASES['default'].get('DISABLE_SERVER_SIDE_CURSORS')"
    )
    assert resultado.stdout == "True", resultado.stderr
