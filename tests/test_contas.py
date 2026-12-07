"""Testes de contas: cadastro, login, limite de tentativas, recuperação de senha e dois fatores."""

import re
import time

import pytest
from allauth.account.models import EmailAddress
from allauth.mfa.recovery_codes.internal.auth import RecoveryCodes
from allauth.mfa.totp.internal.auth import TOTP, format_hotp_value, generate_totp_secret, hotp_value
from django.contrib.auth import get_user_model
from django.core import mail

pytestmark = pytest.mark.django_db

SENHA = "SenhaForte#2026!"


def criar_usuario(email="ana@exemplo.com", verificado=True):
    usuario = get_user_model().objects.create_user(email, password=SENHA)
    EmailAddress.objects.create(user=usuario, email=email, primary=True, verified=verificado)
    return usuario


def entrar(client, email="ana@exemplo.com", senha=SENHA):
    return client.post("/contas/login/", {"login": email, "password": senha})


# ---------- Modelo de usuário ----------

def test_usuario_e_identificado_pelo_email_em_minusculas():
    usuario = get_user_model().objects.create_user("Ana@Exemplo.COM", password=SENHA)
    assert usuario.email == "ana@exemplo.com"
    assert not hasattr(usuario, "username") or usuario.username is None
    assert usuario.password.startswith("argon2$argon2id$")


# ---------- Cadastro ----------

def test_cadastro_exige_confirmacao_do_email(client):
    resposta = client.post(
        "/contas/signup/",
        {"email": "novo@exemplo.com", "password1": SENHA, "password2": SENHA},
    )
    assert resposta.status_code == 302
    assert "confirm-email" in resposta["Location"]
    assert get_user_model().objects.filter(email="novo@exemplo.com").exists()
    assert not EmailAddress.objects.get(email="novo@exemplo.com").verified
    assert len(mail.outbox) == 1  # e-mail com o código de confirmação
    # Ainda não está logado de verdade.
    assert "_auth_user_id" not in client.session
    assert client.get("/fatura/").status_code == 302  # manda para o login


def test_cadastro_recusa_senha_fraca(client):
    resposta = client.post(
        "/contas/signup/",
        {"email": "fraca@exemplo.com", "password1": "12345678", "password2": "12345678"},
    )
    assert resposta.status_code == 200
    assert not get_user_model().objects.filter(email="fraca@exemplo.com").exists()


def test_cadastro_com_email_existente_nao_revela_a_conta(client):
    criar_usuario()
    resposta = client.post(
        "/contas/signup/",
        {"email": "ana@exemplo.com", "password1": SENHA, "password2": SENHA},
    )
    # Mesmo comportamento de um cadastro novo: não diz "e-mail já cadastrado".
    assert resposta.status_code == 302
    assert "confirm-email" in resposta["Location"]
    assert get_user_model().objects.filter(email="ana@exemplo.com").count() == 1


# ---------- Login ----------

def test_login_com_email_nao_confirmado_nao_entra(client):
    criar_usuario(verificado=False)
    resposta = entrar(client)
    assert "confirm-email" in resposta["Location"]
    assert "_auth_user_id" not in client.session


def test_login_correto(client):
    criar_usuario()
    resposta = entrar(client)
    assert resposta.status_code == 302
    assert client.get("/").status_code == 200  # Início com os resumos
    pagina = client.get("/conta/").content.decode()
    assert "ana@exemplo.com" in pagina
    assert "Proteja sua conta" in pagina  # incentivo a ativar dois fatores


def test_senha_errada_tem_mensagem_generica(client):
    criar_usuario()
    resposta = entrar(client, senha="errada-123456")
    assert resposta.status_code == 200
    assert "_auth_user_id" not in client.session


def test_bloqueio_apos_tentativas_erradas(client):
    criar_usuario()
    for _ in range(5):
        entrar(client, senha="errada-123456")
    # Mesmo com a senha certa, a conta fica bloqueada por alguns minutos.
    resposta = entrar(client)
    assert resposta.status_code == 200
    assert "_auth_user_id" not in client.session


def test_sair_exige_botao_e_nao_link(client):
    criar_usuario()
    entrar(client)
    client.get("/contas/logout/")  # abrir o endereço não desloga
    assert "_auth_user_id" in client.session
    client.post("/contas/logout/")
    assert "_auth_user_id" not in client.session


# ---------- Recuperação de senha ----------

def test_recuperacao_de_senha_funciona_uma_unica_vez(client):
    criar_usuario()
    client.post("/contas/password/reset/", {"email": "ana@exemplo.com"})
    assert len(mail.outbox) == 1
    link = re.search(r"https?://[^/]+(/contas/password/reset/key/\S+/)", mail.outbox[0].body).group(1)

    resposta = client.get(link, follow=True)
    url_formulario = resposta.redirect_chain[-1][0] if resposta.redirect_chain else link
    nova = "OutraSenhaForte#2027"
    resposta = client.post(url_formulario, {"password1": nova, "password2": nova})
    assert resposta.status_code == 302
    assert entrar(client, senha=nova).status_code == 302

    # Usar o mesmo link de novo não funciona.
    client.post("/contas/logout/")
    resposta = client.get(link, follow=True)
    assert "password1" not in resposta.content.decode()


def test_recuperacao_para_email_desconhecido_responde_igual(client):
    resposta = client.post("/contas/password/reset/", {"email": "ninguem@exemplo.com"})
    assert resposta.status_code == 302
    assert "password/reset/done" in resposta["Location"]


# ---------- Dois fatores ----------

def _codigo_atual(segredo):
    return format_hotp_value(hotp_value(segredo, int(time.time()) // 30))


def test_login_com_dois_fatores_exige_codigo(client):
    usuario = criar_usuario()
    segredo = generate_totp_secret()
    TOTP.activate(usuario, segredo)
    RecoveryCodes.activate(usuario)

    resposta = entrar(client)
    assert "/contas/2fa/authenticate/" in resposta["Location"]
    assert "_auth_user_id" not in client.session  # senha certa não basta

    client.post("/contas/2fa/authenticate/", {"code": "000000"})
    assert "_auth_user_id" not in client.session

    client.post("/contas/2fa/authenticate/", {"code": _codigo_atual(segredo)})
    assert "_auth_user_id" in client.session
    assert "Proteja sua conta" not in client.get("/conta/").content.decode()


def test_paginas_de_seguranca_exigem_login(client):
    for endereco in ["/contas/2fa/", "/contas/password/change/", "/contas/sessions/"]:
        resposta = client.get(endereco)
        assert resposta.status_code == 302
        assert "/contas/login/" in resposta["Location"]


def test_tela_de_login_oferece_chave_de_acesso_e_respeita_csp(client):
    resposta = client.get("/contas/login/")
    html = resposta.content.decode()
    assert 'id="passkey_login"' in html
    assert "unsafe-inline" not in resposta.headers["Content-Security-Policy"]
    # Sem credenciais configuradas, não aparece botão do Google.
    assert "google" not in html.lower()


# ---------- Painel administrativo ----------

def test_painel_admin_usa_o_login_do_site(client):
    resposta = client.get("/gestao-interna/login/")
    assert resposta.status_code == 302
    assert "/contas/login/" in resposta["Location"]
