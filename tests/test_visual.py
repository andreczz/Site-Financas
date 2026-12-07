"""Testes do novo visual: menu inferior, ícones, prévia do cartão e rótulos."""

import re

import pytest
from django.contrib.auth import get_user_model
from django.template import Context, Template

from faturas.servicos import cadastrar_cartao

pytestmark = pytest.mark.django_db


@pytest.fixture
def cliente_ana(client):
    ana = get_user_model().objects.create_user("ana@exemplo.com", password="x")
    cadastrar_cartao(ana, apelido="nubank", instituicao="Nubank", dia_fechamento=3, dia_vencimento=10)
    client.force_login(ana)
    return client


def item_ativo(pagina):
    achado = re.search(r'class="menu-item ativo"[^>]*aria-current="page"[^>]*>.*?</svg></span>(\w+)', pagina, re.S)
    return achado.group(1) if achado else None


def test_visitante_nao_ve_o_menu(client):
    pagina = client.get("/").content.decode()
    assert 'class="menu"' not in pagina
    assert "Criar conta" in pagina


@pytest.mark.parametrize("endereco, esperado", [
    ("/fatura/", "Fatura"),
    ("/fatura/cartoes/", "Cartões"),
    ("/fatura/cartoes/novo/", "Cartões"),
    ("/conta/", "Conta"),
    ("/contas/password/change/", "Conta"),
])
def test_menu_marca_a_pagina_aberta(cliente_ana, endereco, esperado):
    pagina = cliente_ana.get(endereco).content.decode()
    assert item_ativo(pagina) == esperado
    assert pagina.count('aria-current="page"') == 1


def test_cartao_aparece_com_a_cor_do_banco(cliente_ana):
    pagina = cliente_ana.get("/fatura/cartoes/").content.decode()
    assert "cv cor-nubank" in pagina
    assert "Padrão" in pagina


def test_icone_desconhecido_nao_desenha_nada():
    html = Template('{% load visual %}[{% icone "nao-existe" %}]{% icone "check" "ic ok" %}').render(Context())
    assert html.startswith("[]")
    assert 'class="ic ok"' in html


def test_icone_por_categoria():
    t = Template('{% load visual %}{{ "Alimentação"|icone_categoria:"Supermercado" }} '
                 '{{ "Alimentação"|icone_categoria:"Delivery" }} {{ "Inventada"|icone_categoria:"" }}')
    assert t.render(Context()) == "carrinho talher etiqueta"


def test_previa_do_novo_cartao_mostra_o_que_foi_digitado_sem_virar_codigo(cliente_ana):
    resposta = cliente_ana.post("/fatura/cartoes/novo/", {
        "apelido": "<b>x</b>", "instituicao": "<script>alert(1)</script>", "dia_fechamento": "40",
        "dia_vencimento": "1", "compras_no_dia_do_fechamento": "seguinte",
    })
    pagina = resposta.content.decode()
    assert 'id="previa-cartao"' in pagina
    assert "<script>alert(1)</script>" not in pagina
    assert "&lt;script&gt;" in pagina


def test_telas_de_conta_sem_dois_pontos_nos_rotulos(client):
    pagina = client.get("/contas/login/").content.decode()
    rotulos = re.findall(r"<label[^>]*>([^<]*)</label>", pagina)
    assert "E-mail" in rotulos and "Senha" in rotulos
    assert not any(r.strip().endswith(":") for r in rotulos)


def test_conta_leva_para_seguranca_com_2fa_e_chaves(cliente_ana):
    conta = cliente_ana.get("/conta/").content.decode()
    assert "/conta/seguranca/" in conta and "Dois fatores e chaves de acesso" not in conta
    pagina = cliente_ana.get("/conta/seguranca/").content.decode()
    assert "Autenticação de dois fatores (2FA)" in pagina and "Chaves de acesso" in pagina
    assert "/contas/2fa/totp/activate/" in pagina and "/contas/2fa/webauthn/add/" in pagina
    assert item_ativo(pagina) == "Conta"


def test_seguranca_exige_login(client):
    resposta = client.get("/conta/seguranca/")
    assert resposta.status_code == 302 and "/contas/login/" in resposta["Location"]


def test_politica_de_privacidade_publica_e_linkada(client, settings):
    settings.CONTATO_PRIVACIDADE = "contato@exemplo.com"
    html = client.get("/privacidade/").content.decode()
    assert "LGPD" in html and "mailto:contato@exemplo.com" in html
    assert 'href="/privacidade/"' in client.get("/").content.decode()
    assert 'href="/privacidade/"' in client.get("/contas/signup/").content.decode()
