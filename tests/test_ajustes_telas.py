"""Ajustes de usabilidade: senha (regras e mensagens), código com prazo, dias do cartão, avisos."""

import time

import pytest
from allauth.account.internal.flows.email_verification_by_code import EMAIL_VERIFICATION_CODE_SESSION_KEY
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from faturas.forms import NovoCartaoForm

pytestmark = pytest.mark.django_db


def _erros(senha, email="andre20hc@yahoo.com.br"):
    try:
        validate_password(senha, get_user_model()(email=email))
        return []
    except ValidationError as e:
        return e.messages


def test_senha_exige_simbolo():
    assert _erros("bananaverde22") == ["A senha precisa ter pelo menos um símbolo, como ! @ # $ %."]
    assert _erros("banana-verde22") == []


def test_mensagem_de_senha_parecida_com_o_email():
    assert "A senha é muito parecida com o seu e-mail." in _erros("Andre20HC@!x")


def test_mensagens_de_senha_em_portugues_claro():
    erros = _erros("1234567")
    assert "A senha precisa ter pelo menos 10 caracteres." in erros
    assert "A senha não pode ter só números." in erros


def test_cadastro_recusa_senha_sem_simbolo(client):
    resposta = client.post("/contas/signup/", {
        "email": "nova@exemplo.com", "password1": "bananaverde22", "password2": "bananaverde22",
    })
    assert "pelo menos um símbolo" in resposta.content.decode()
    assert not get_user_model().objects.filter(email="nova@exemplo.com").exists()


def test_paginas_carregam_scripts_de_senha_e_avisos(client):
    html = client.get("/contas/signup/").content.decode()
    assert "js/senha.js" in html and "js/mensagens.js" in html
    assert "e um símbolo, como ! @ # $ %" in html  # frase fixa, para quem não tem JavaScript


def test_codigo_mostra_prazo_e_nao_tem_frase_apressada(client):
    client.post("/contas/signup/", {
        "email": "nova@exemplo.com", "password1": "banana-verde22", "password2": "banana-verde22",
    })
    html = client.get("/contas/confirm-email/").content.decode()
    assert "insira-o logo" not in html
    assert 'data-segundos="' in html and "O código vale por mais" in html
    assert "Enviar um novo código" in html and "Código:" not in html


def test_prazo_do_codigo_conta_desde_o_envio(client):
    client.post("/contas/signup/", {
        "email": "nova@exemplo.com", "password1": "banana-verde22", "password2": "banana-verde22",
    })
    sessao = client.session
    estado = sessao[EMAIL_VERIFICATION_CODE_SESSION_KEY]
    estado["at"] = time.time() - 10 * 60  # enviado há 10 minutos
    sessao[EMAIL_VERIFICATION_CODE_SESSION_KEY] = estado
    sessao.save()
    html = client.get("/contas/confirm-email/").content.decode()
    assert "<strong>5:00</strong>" in html or "<strong>4:59</strong>" in html


@pytest.mark.parametrize("campo, valor, erro", [
    ("dia_vencimento", "82", "Selecione um dia entre 01 e 31."),
    ("dia_vencimento", "0", "Selecione um dia entre 01 e 31."),
    ("dia_fechamento", "32", "Selecione um dia entre 01 e 31."),
    ("dia_vencimento", "ab", "Digite só números."),
])
def test_dias_impossiveis_tem_mensagem_clara(django_user_model, campo, valor, erro):
    dados = {"apelido": "xp", "banco": "xp", "tipo_fechamento": "dia", "dia_fechamento": "25",
             "dia_vencimento": "1", "compras_no_dia_do_fechamento": "seguinte"}
    dados[campo] = valor
    form = NovoCartaoForm(dados)
    assert not form.is_valid()
    assert erro in form.errors[campo]


def test_campos_de_dia_tem_dois_digitos_e_calendario(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("a@b.com", password="x"))
    html = client.get("/fatura/cartoes/novo/").content.decode()
    assert html.count('maxlength="2"') == 3
    assert html.count('class="abrir-calendario"') == 2  # fechamento e vencimento; "dias antes" não
    assert "js/dia.js" in html


def test_avisos_tem_botao_de_fechar(client, django_user_model):
    usuario = django_user_model.objects.create_user("a@b.com", password="senha-forte-123")
    from allauth.account.models import EmailAddress
    EmailAddress.objects.create(user=usuario, email="a@b.com", verified=True, primary=True)
    resposta = client.post("/contas/login/", {"login": "a@b.com", "password": "senha-forte-123"}, follow=True)
    html = resposta.content.decode()
    assert 'data-nivel="success"' in html and 'class="fechar-mensagem"' in html


def test_senha_comum_diz_que_e_fraca():
    assert "Essa senha é muito fraca. Tente uma mais forte, misturando letras, números e símbolos." in _erros("p@ssw0rd")
