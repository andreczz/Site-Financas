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
    assert resposta.json() == {"status": "ok"}
    assert "no-cache" in resposta.headers["Cache-Control"]


def test_saude_so_aceita_get(client):
    assert client.post("/saude/").status_code == 405


@pytest.mark.django_db
def test_senhas_usam_argon2(django_user_model):
    usuario = django_user_model.objects.create_user("teste", password="UmaSenhaLonga#2026")
    assert usuario.password.startswith("argon2$argon2id$")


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
