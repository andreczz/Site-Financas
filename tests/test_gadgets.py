"""Início personalizável: ordem, tamanho e visibilidade dos gadgets, salvos na conta."""

import json
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model

from faturas.resumo import resumo_inicio
from faturas.servicos import cadastrar_cartao, registrar_texto
from paginas.gadgets import Gadget, marcar_sozinhos, montar_gadgets, validar_layout

HOJE = date(2026, 12, 7)
AGORA = datetime(2026, 12, 7, 12, tzinfo=ZoneInfo("America/Sao_Paulo"))
pytestmark = pytest.mark.django_db


@pytest.fixture
def ana(db):
    return get_user_model().objects.create_user("ana@exemplo.com", password="x")


@pytest.fixture
def cartoes(ana):
    xp = cadastrar_cartao(ana, apelido="xp", instituicao="XP", dia_fechamento=25, dia_vencimento=1)
    nu = cadastrar_cartao(ana, apelido="nubank", instituicao="Nubank", dia_fechamento=3, dia_vencimento=10)
    return xp, nu


def _ids(gadgets):
    return [(g.id, g.tamanho, g.visivel, g.sozinho) for g in gadgets]


# ---------- Regras ----------

def _g(tamanho):
    return Gadget("x", "fatura", tamanho, "x")


@pytest.mark.parametrize("tamanhos, sozinhos", [
    ("ppp", [False, False, True]),      # 3 cartões: o terceiro ocupa a linha toda
    ("pmp", [True, False, True]),
    ("pppp", [False, False, False, False]),
    ("mg", [False, False]),
])
def test_pequeno_sem_par_ocupa_a_linha(tamanhos, sozinhos):
    gadgets = [_g(t) for t in tamanhos]
    marcar_sozinhos(gadgets)
    assert [g.sozinho for g in gadgets] == sozinhos


def _na_tela(gadgets):
    return [(g.id, g.tamanho, g.sozinho) for g in gadgets]


def test_padrao_e_layout_salvo(ana, cartoes):
    xp, nu = cartoes
    resumo = resumo_inicio(ana, HOJE)
    na_tela, galeria = montar_gadgets(resumo, [])
    assert _na_tela(na_tela) == [
        (f"fatura-{xp.pk}", "p", False), (f"fatura-{nu.pk}", "p", False),
        ("vencimentos", "m", False), ("parcelas", "m", False),
    ]
    # A galeria tem todos os gadgets; os que já estão na tela ficam com a vaga vazia.
    assert [g.titulo for g in galeria] == ["Faturas", "Vencimentos", "Parcelas"]
    assert [g.id for g in galeria[0].gadgets] == [f"fatura-{xp.pk}", f"fatura-{nu.pk}", "faturas", "faturas-detalhe"]
    assert not galeria[0].todos_na_tela

    salvo = {"gadgets": ["parcelas-6", f"fatura-{nu.pk}", "cartao-apagado", "vencimento", "faturas"]}
    na_tela, _ = montar_gadgets(resumo, salvo)
    assert _na_tela(na_tela) == [
        ("parcelas-6", "g", False), (f"fatura-{nu.pk}", "p", False), ("vencimento", "p", False), ("faturas", "m", False),
    ]
    # Tudo removido: o Início fica só com o Registro rápido.
    assert montar_gadgets(resumo, {"gadgets": []})[0] == []
    # Formato antigo ou estragado: volta ao padrão.
    assert len(montar_gadgets(resumo, [{"id": "futuras"}])[0]) == 4


@pytest.mark.parametrize("dados", [
    "texto", [1], ["parcelas", "parcelas"], ["fatura-999999"], ["nao-existe"],
])
def test_layout_invalido_e_recusado(ana, cartoes, dados):
    with pytest.raises(ValueError):
        validar_layout(dados, resumo_inicio(ana, HOJE))


# ---------- Telas ----------

@pytest.fixture
def cliente(client, ana):
    client.force_login(ana)
    return client


def test_inicio_tem_editar_galeria_e_gadgets(cliente, cartoes):
    pagina = cliente.get("/").content.decode()
    assert ">Editar<" in pagina.replace("</svg>", ">") and "Adicionar gadget" in pagina
    assert "inicio-personalizar.js" in pagina
    # Na tela: 2 faturas, vencimentos, parcelas. Na galeria: os outros 6, com prévia.
    assert pagina.count('data-gadget="') == 4 + 6
    assert "Agenda de vencimentos" in pagina and "Parcelas futuras, 6 meses" in pagina


def test_salvar_e_restaurar(cliente, ana, cartoes):
    xp, nu = cartoes
    ids = ["agenda", f"fatura-{xp.pk}", "parcelas-mes"]
    assert cliente.post("/inicio/layout/", {"layout": json.dumps(ids)}).status_code == 200
    ana.refresh_from_db()
    assert ana.layout_inicio == {"gadgets": ids}
    pagina = cliente.get("/").content.decode()
    tela = pagina.split("data-galeria")[0]
    assert tela.index('data-gadget="agenda"') < tela.index(f'data-gadget="fatura-{xp.pk}"')
    assert f'data-gadget="fatura-{nu.pk}"' not in tela  # removido da tela, mas está na galeria
    assert f'data-gadget="fatura-{nu.pk}"' in pagina

    assert cliente.post("/inicio/layout/", {"restaurar": "1"}).status_code == 200
    ana.refresh_from_db()
    assert ana.layout_inicio == []


def test_salvar_recusa_dados_ruins_e_cartao_de_outra_pessoa(cliente, ana, cartoes):
    beto = get_user_model().objects.create_user("beto@exemplo.com", password="x")
    dele = cadastrar_cartao(beto, apelido="dele", instituicao="XP", dia_fechamento=25, dia_vencimento=1)
    for dados in ("{", json.dumps([f"fatura-{dele.pk}"])):
        assert cliente.post("/inicio/layout/", {"layout": dados}).status_code == 400
    ana.refresh_from_db()
    assert ana.layout_inicio == []


def test_salvar_exige_login_e_post(client, cliente):
    assert cliente.get("/inicio/layout/").status_code == 405
    client.logout()
    assert client.post("/inicio/layout/", {"layout": "[]"}).status_code == 302


def test_cada_gadget_mostra_o_seu_tamanho(cliente, ana, cartoes):
    xp, _ = cartoes
    registrar_texto(ana, "tv 1200 em 12x", cartao_padrao=xp, agora=AGORA)
    cliente.post("/inicio/layout/", {"layout": json.dumps(["parcelas", "parcelas-6", "faturas-detalhe"])})
    pagina = cliente.get("/").content.decode()
    assert 'class="gadget tam-m" data-gadget="parcelas"' in pagina
    assert 'class="gadget tam-g" data-gadget="parcelas-6"' in pagina
    assert pagina.count('class="g-fatura-linha"') >= 2
