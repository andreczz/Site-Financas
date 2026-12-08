"""Todas as telas de conta abrem sem erro, inclusive com chave de acesso e códigos de recuperação."""

import pytest
from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from allauth.mfa.recovery_codes.internal.auth import RecoveryCodes

pytestmark = pytest.mark.django_db


@pytest.fixture
def ana(django_user_model):
    usuario = django_user_model.objects.create_user("ana@exemplo.com", password="senha-forte-123")
    EmailAddress.objects.create(user=usuario, email="ana@exemplo.com", verified=True, primary=True)
    return usuario


@pytest.fixture
def com_chave(ana):
    Authenticator.objects.create(
        user=ana, type=Authenticator.Type.WEBAUTHN, data={"name": "iPhone", "credential": {}, "passwordless": True}
    )
    RecoveryCodes.activate(ana)
    return ana


@pytest.mark.parametrize("url", [
    "/conta/", "/conta/seguranca/", "/conta/excluir/", "/privacidade/",
    "/contas/email/", "/contas/password/change/", "/contas/sessions/",
    "/contas/2fa/webauthn/", "/contas/2fa/recovery-codes/", "/contas/2fa/totp/activate/",
])
def test_telas_de_conta_abrem(client, com_chave, url):
    client.force_login(com_chave)
    resposta = client.get(url)
    assert resposta.status_code in (200, 302), f"{url} respondeu {resposta.status_code}"


def test_lista_de_chaves_mostra_a_chave(client, com_chave):
    client.force_login(com_chave)
    html = client.get("/contas/2fa/webauthn/").content.decode()
    assert "iPhone" in html and "Não especificado" not in html and "Adicionar chave de acesso" in html


def test_email_unico_so_mostra_endereco_e_selos(client, ana):
    client.force_login(ana)
    html = client.get("/contas/email/").content.decode()
    for botao in ("Tornar principal", "Reenviar verificação", "Remover", 'type="radio"'):
        assert botao not in html
    assert 'class="selo verificado"' in html and 'class="selo principal"' in html


def test_com_dois_emails_mostra_tornar_principal(client, ana):
    EmailAddress.objects.create(user=ana, email="outro@exemplo.com", verified=True, primary=False)
    client.force_login(ana)
    html = client.get("/contas/email/").content.decode()
    assert "Tornar principal" in html and "Remover" in html
    assert "Reenviar verificação" not in html  # os dois já estão verificados


def test_email_unico_nao_verificado_pode_reenviar(client, ana):
    EmailAddress.objects.filter(user=ana).update(verified=False)
    client.force_login(ana)
    assert "Reenviar verificação" in client.get("/contas/email/").content.decode()


# ---------- Códigos de recuperação: senha toda vez ----------

def _confirmar_senha(client, proximo):
    return client.post(f"/contas/reauthenticate/?next={proximo}", {"password": "senha-forte-123", "next": proximo})


def test_codigos_pedem_senha_toda_vez(client, com_chave):
    client.force_login(com_chave)
    url = "/contas/2fa/recovery-codes/"
    primeira = client.get(url)
    assert primeira.status_code == 302 and "/contas/reauthenticate/" in primeira["Location"]

    _confirmar_senha(client, url)
    vendo = client.get(url)
    assert vendo.status_code == 200 and "Cada código entra uma vez" in vendo.content.decode()

    de_novo = client.get(url)  # recarregar ou voltar depois: pede a senha outra vez
    assert de_novo.status_code == 302 and "/contas/reauthenticate/" in de_novo["Location"]


def test_confirmacao_antiga_nao_libera_os_codigos(client, com_chave, monkeypatch):
    import time as relogio
    client.force_login(com_chave)
    _confirmar_senha(client, "/conta/")
    agora = relogio.time()
    monkeypatch.setattr("contas.codigos.time.time", lambda: agora + 300)
    resposta = client.get("/contas/2fa/recovery-codes/")
    assert resposta.status_code == 302


# ---------- Outras telas ----------

def test_confirmar_acesso_com_texto_claro_e_opcoes_separadas(client, com_chave):
    client.force_login(com_chave)
    html = client.get("/contas/reauthenticate/").content.decode()
    assert "Digite sua senha novamente." in html and "reautentique" not in html
    assert 'class="grupo-botoes"' in html and 'class="btn btn-cheio btn-contorno"' in html
    assert "Senha:" not in html


def test_chave_do_autenticador_fica_escondida(client, ana):
    client.force_login(ana)
    _confirmar_senha(client, "/conta/")
    html = client.get("/contas/2fa/totp/activate/").content.decode()
    assert '<details class="chave-totp">' in html
    assert 'alt="QR code para o app autenticador"' in html
    assert "Código do autenticador:" not in html


def test_sessoes_mostram_aparelho_sem_ip(client, ana):
    client.defaults["HTTP_USER_AGENT"] = (
        "Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 "
        "(KHTML, like Gecko) Version/27.2 Mobile/15E148 Safari/604.1"
    )
    client.post("/contas/login/", {"login": "ana@exemplo.com", "password": "senha-forte-123"})
    html = client.get("/contas/sessions/").content.decode()
    assert "iPhone · Safari" in html and "Este aparelho" in html
    assert "Aparelhos conectados" in html and "Iniciado em" in html
    assert "127.0.0.1" not in html and "Endereço IP" not in html


@pytest.mark.parametrize("url, destino", [
    ("/contas/email/", "/conta/"),
    ("/contas/password/change/", "/conta/"),
    ("/contas/sessions/", "/conta/"),
    ("/contas/2fa/webauthn/", "/conta/seguranca/"),
    ("/privacidade/", "/conta/"),
])
def test_telas_de_conta_tem_voltar(client, com_chave, url, destino):
    client.force_login(com_chave)
    assert f'<a class="link-acao" href="{destino}">Voltar</a>' in client.get(url).content.decode()


def test_telas_de_entrada_voltam_para_o_inicio(client):
    assert '<a class="link-acao" href="/">Voltar</a>' in client.get("/contas/login/").content.decode()


def test_paginas_nao_ficam_guardadas_no_navegador(client, ana):
    for url in ("/", "/contas/login/"):
        assert "no-store" in client.get(url)["Cache-Control"]
    client.force_login(ana)
    for url in ("/", "/conta/", "/contas/email/", "/fatura/"):
        cabecalho = client.get(url)["Cache-Control"]
        assert "no-store" in cabecalho and "private" in cabecalho, url
