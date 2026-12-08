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
