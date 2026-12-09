"""Testes das telas (etapa 5): registro, painel da fatura e cartões."""

import re

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from faturas.models import Cartao, Compra
from faturas.servicos import cadastrar_cartao

pytestmark = pytest.mark.django_db


@pytest.fixture
def ana():
    return get_user_model().objects.create_user("ana@exemplo.com", password="x")


@pytest.fixture
def beto():
    return get_user_model().objects.create_user("beto@exemplo.com", password="x")


@pytest.fixture
def cliente_ana(client, ana):
    client.force_login(ana)
    return client


def cartao(usuario, apelido="xp", **extras):
    dados = {"instituicao": "XP", "dia_fechamento": 25, "dia_vencimento": 1} | extras
    return cadastrar_cartao(usuario, apelido=apelido, **dados)


def registrar(cliente, texto, cartao_obj, **extras):
    dados = {"texto": texto, "cartao": cartao_obj.pk, "fuso": "America/Sao_Paulo"} | extras
    return cliente.post("/fatura/registrar/", dados)


# ---------- Acesso ----------

def test_paginas_exigem_login(client):
    for endereco in ["/fatura/", "/fatura/cartoes/", "/fatura/cartoes/novo/", "/conta/"]:
        resposta = client.get(endereco)
        assert resposta.status_code == 302 and "/contas/login/" in resposta["Location"]


def test_sem_cartao_mostra_convite_para_cadastrar(cliente_ana):
    assert "Cadastre seu primeiro cartão" in cliente_ana.get("/fatura/").content.decode()


# ---------- Registro ----------

def test_registrar_mostra_resumo_e_recarregar_nao_duplica(cliente_ana, ana):
    xp = cartao(ana, meta_centavos=200000, saldo_inicial_centavos=120000)
    resposta = registrar(cliente_ana, "R$ 50 iFood", xp)
    assert resposta.status_code == 302  # redireciona: F5 não reenvia

    pagina = cliente_ana.get(resposta["Location"]).content.decode()
    assert "Registrada: iFood" in pagina
    assert "Alimentação — Delivery" in pagina
    assert "R$ 1.200,00" in pagina and "R$ 1.250,00" in pagina
    assert "62% usado, restam R$ 750,00" in pagina

    # Recarregar a página: o resumo some e nada é registrado de novo.
    pagina = cliente_ana.get(resposta["Location"]).content.decode()
    assert "Registrada:" not in pagina
    assert Compra.objects.do_usuario(ana).count() == 1


def test_compra_parcelada_aparece_com_numero_da_parcela(cliente_ana, ana):
    xp = cartao(ana)
    registrar(cliente_ana, "videogame 600 em 3x", xp)
    pagina = cliente_ana.get("/fatura/").content.decode()
    assert "Próximas faturas" in pagina and "R$ 400,00" in pagina
    assert re.search(r"videogame\s*<span class=\"parcela\">1/3</span>", pagina)


def test_erro_de_linha_e_explicado(cliente_ana, ana):
    xp = cartao(ana)
    registrar(cliente_ana, "mercado", xp)
    pagina = cliente_ana.get("/fatura/").content.decode()
    assert "Não registrei" in pagina and "Não encontrei o valor" in pagina


def test_duplicadas_pedem_confirmacao(cliente_ana, ana):
    xp = cartao(ana)
    registrar(cliente_ana, "uber 15\nuber 15", xp)
    pagina = cliente_ana.get("/fatura/").content.decode()
    assert "compras repetidas" in pagina and Compra.objects.count() == 0

    registrar(cliente_ana, "uber 15\nuber 15", xp, confirmar="on")
    assert Compra.objects.do_usuario(ana).count() == 2


def test_fuso_do_celular_e_salvo_e_fuso_invalido_ignorado(cliente_ana, ana):
    xp = cartao(ana)
    registrar(cliente_ana, "uber 10", xp, fuso="Europe/Lisbon")
    ana.refresh_from_db()
    assert ana.fuso_horario == "Europe/Lisbon"
    registrar(cliente_ana, "uber 10", xp, fuso="<script>")
    ana.refresh_from_db()
    assert ana.fuso_horario == "Europe/Lisbon"


def test_ultimo_cartao_usado_fica_selecionado(cliente_ana, ana):
    cartao(ana, "xp")
    nubank = cartao(ana, "nubank")
    registrar(cliente_ana, "uber 10", nubank)
    pagina = cliente_ana.get("/fatura/").content.decode()
    assert "@nubank, XP" in pagina  # fatura do nubank aberta por padrão


def test_compra_com_apelido_abre_a_fatura_do_cartao_usado(cliente_ana, ana):
    xp = cartao(ana, "xp")
    cartao(ana, "nubank")
    resposta = registrar(cliente_ana, "tênis 600 em 3x @nubank", xp)
    assert resposta["Location"].endswith("?cartao=nubank")


# ---------- Isolamento entre usuários ----------

def test_nao_registra_no_cartao_de_outra_pessoa(cliente_ana, ana, beto):
    cartao(ana)
    do_beto = cartao(beto, "nubank")
    resposta = registrar(cliente_ana, "uber 10", do_beto)
    assert resposta.status_code == 200  # formulário recusado
    assert Compra.objects.count() == 0


def test_nao_ve_fatura_de_outra_pessoa_pelo_apelido(cliente_ana, ana, beto):
    cartao(ana, "xp")
    do_beto = cartao(beto, "nubank")
    Client().force_login(beto)
    pagina = cliente_ana.get("/fatura/?cartao=nubank").content.decode()
    assert "@nubank" not in pagina
    assert "@xp" in pagina
    assert do_beto.pk  # existe, mas Ana não alcança


def test_nao_edita_nem_torna_padrao_cartao_de_outra_pessoa(cliente_ana, beto):
    do_beto = cartao(beto, "nubank")
    assert cliente_ana.get(f"/fatura/cartoes/{do_beto.pk}/editar/").status_code == 404
    assert cliente_ana.post(f"/fatura/cartoes/{do_beto.pk}/editar/", {"instituicao": "Hack"}).status_code == 404
    assert cliente_ana.post(f"/fatura/cartoes/{do_beto.pk}/padrao/").status_code == 404
    do_beto.refresh_from_db()
    assert do_beto.instituicao == "XP"


# ---------- Cartões ----------

def test_cadastrar_cartao_pelo_formulario(cliente_ana, ana):
    resposta = cliente_ana.post("/fatura/cartoes/novo/", {
        "apelido": "XP Black", "instituicao": "XP", "dia_fechamento": "25", "dia_vencimento": "1",
        "compras_no_dia_do_fechamento": "atual", "meta": "2.000", "limite": "", "saldo_inicial": "1.200,00",
    })
    assert resposta.status_code == 302
    c = Cartao.objects.get(usuario=ana)
    assert (c.apelido, c.meta_centavos, c.limite_centavos, c.compras_no_dia_do_fechamento) == (
        "xp-black", 200000, None, "atual"
    )
    # Depois do cadastro, oferece cadastrar parcelas em andamento (dá para pular).
    assert resposta["Location"] == "/fatura/cartoes/parcelas-em-andamento/?cartao=xp-black&novo=1"
    assert "Pular" in cliente_ana.get(resposta["Location"]).content.decode()
    assert "R$ 1.200,00" in cliente_ana.get("/fatura/?cartao=xp-black").content.decode()


def test_formulario_de_cartao_recusa_dados_invalidos(cliente_ana, ana):
    cartao(ana, "xp")
    resposta = cliente_ana.post("/fatura/cartoes/novo/", {
        "apelido": "xp", "instituicao": "XP", "dia_fechamento": "40", "dia_vencimento": "1",
        "compras_no_dia_do_fechamento": "seguinte", "meta": "abc",
    })
    pagina = resposta.content.decode()
    assert resposta.status_code == 200
    assert "Valor não reconhecido" in pagina
    assert Cartao.objects.filter(usuario=ana).count() == 1


def test_apelido_repetido_tem_mensagem_clara(cliente_ana, ana):
    cartao(ana, "xp")
    resposta = cliente_ana.post("/fatura/cartoes/novo/", {
        "apelido": "XP", "instituicao": "XP", "dia_fechamento": "25", "dia_vencimento": "1",
        "compras_no_dia_do_fechamento": "seguinte",
    })
    assert "Você já tem um cartão com esse apelido" in resposta.content.decode()


def test_editar_meta_e_tornar_padrao(cliente_ana, ana):
    cartao(ana, "xp")
    nubank = cartao(ana, "nubank")
    resposta = cliente_ana.post(f"/fatura/cartoes/{nubank.pk}/editar/", {
        "apelido": "nubank", "banco": "outro", "instituicao": "Nu", "tipo_fechamento": "dia",
        "dia_fechamento": "25", "dia_vencimento": "1", "compras_no_dia_do_fechamento": "seguinte",
        "textura": "lisa", "cor": "", "meta": "1.500,50", "limite": "",
    })
    assert resposta.status_code == 302
    cliente_ana.post(f"/fatura/cartoes/{nubank.pk}/padrao/")
    nubank.refresh_from_db()
    assert (nubank.instituicao, nubank.meta_centavos, nubank.padrao) == ("Nu", 150050, True)


# ---------- Segurança das páginas ----------

def test_formularios_exigem_token_csrf(ana):
    cliente = Client(enforce_csrf_checks=True)
    cliente.force_login(ana)
    xp = cartao(ana)
    assert cliente.post("/fatura/registrar/", {"texto": "uber 10", "cartao": xp.pk}).status_code == 403
    assert Compra.objects.count() == 0


def test_texto_digitado_nao_vira_codigo_na_pagina(cliente_ana, ana):
    xp = cartao(ana)
    registrar(cliente_ana, "<script>alert(1)</script> 10", xp)
    pagina = cliente_ana.get("/fatura/").content.decode()
    assert "<script>alert(1)</script>" not in pagina
    assert "&lt;script&gt;" in pagina


def test_paginas_nao_tem_script_embutido(cliente_ana, ana):
    cartao(ana)
    pagina = cliente_ana.get("/fatura/").content.decode()
    scripts = re.findall(r"<script(?![^>]*\bsrc=)(?![^>]*application/json)[^>]*>", pagina)
    assert scripts == []
