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

def _g(tamanho, visivel=True):
    return Gadget("x", "fatura", tamanho, visivel)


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


def test_escondido_nao_conta_para_formar_par():
    gadgets = [_g("p"), _g("p", visivel=False), _g("p")]
    marcar_sozinhos(gadgets)
    assert [gadgets[0].sozinho, gadgets[2].sozinho] == [False, False]


def test_padrao_e_layout_salvo(ana, cartoes):
    xp, nu = cartoes
    resumo = resumo_inicio(ana, HOJE)
    assert _ids(montar_gadgets(resumo, [])) == [
        (f"fatura-{xp.pk}", "p", True, False), (f"fatura-{nu.pk}", "p", True, False),
        ("vencimentos", "m", True, False), ("futuras", "m", True, False),
    ]
    layout = [{"id": "futuras", "tamanho": "g", "visivel": True},
              {"id": f"fatura-{nu.pk}", "tamanho": "p", "visivel": False},
              {"id": "cartao-apagado", "tamanho": "p", "visivel": True}]
    assert _ids(montar_gadgets(resumo, layout)) == [
        ("futuras", "g", True, False), (f"fatura-{nu.pk}", "p", False, False),
        (f"fatura-{xp.pk}", "p", True, True),  # não estava no layout: vai para o fim
        ("vencimentos", "m", True, False),
    ]


@pytest.mark.parametrize("dados", [
    "texto", [{"id": "futuras", "tamanho": "x", "visivel": True}],
    [{"id": "futuras", "tamanho": "m", "visivel": "sim"}],
    [{"id": "futuras", "tamanho": "m", "visivel": True}] * 2,
    [{"id": "fatura-999999", "tamanho": "m", "visivel": True}],
])
def test_layout_invalido_e_recusado(ana, cartoes, dados):
    with pytest.raises(ValueError):
        validar_layout(dados, resumo_inicio(ana, HOJE))


# ---------- Telas ----------

@pytest.fixture
def cliente(client, ana):
    client.force_login(ana)
    return client


def test_inicio_tem_personalizar_e_gadgets(cliente, cartoes):
    pagina = cliente.get("/").content.decode()
    assert "Personalizar" in pagina and 'data-gadget="vencimentos"' in pagina
    assert "inicio-personalizar.js" in pagina
    assert pagina.count('class="gadget tam-p') == 2


def test_salvar_e_restaurar(cliente, ana, cartoes):
    xp, nu = cartoes
    layout = [{"id": "vencimentos", "tamanho": "g", "visivel": True},
              {"id": f"fatura-{xp.pk}", "tamanho": "m", "visivel": True},
              {"id": f"fatura-{nu.pk}", "tamanho": "p", "visivel": False},
              {"id": "futuras", "tamanho": "p", "visivel": True}]
    resposta = cliente.post("/inicio/layout/", {"layout": json.dumps(layout)})
    assert resposta.status_code == 200
    ana.refresh_from_db()
    assert ana.layout_inicio == layout
    pagina = cliente.get("/").content.decode()
    assert pagina.index('data-gadget="vencimentos"') < pagina.index(f'data-gadget="fatura-{xp.pk}"')
    assert f'tam-p oculto"\n                 data-gadget="fatura-{nu.pk}"' in pagina
    assert 'tam-p sozinho"\n                 data-gadget="futuras"' in pagina

    assert cliente.post("/inicio/layout/", {"layout": "[]"}).status_code == 200
    ana.refresh_from_db()
    assert ana.layout_inicio == []


def test_salvar_recusa_dados_ruins_e_cartao_de_outra_pessoa(cliente, ana, cartoes):
    beto = get_user_model().objects.create_user("beto@exemplo.com", password="x")
    dele = cadastrar_cartao(beto, apelido="dele", instituicao="XP", dia_fechamento=25, dia_vencimento=1)
    for dados in ("{", json.dumps([{"id": f"fatura-{dele.pk}", "tamanho": "p", "visivel": True}])):
        assert cliente.post("/inicio/layout/", {"layout": dados}).status_code == 400
    ana.refresh_from_db()
    assert ana.layout_inicio == []


def test_salvar_exige_login_e_post(client, cliente):
    assert cliente.get("/inicio/layout/").status_code == 405
    client.logout()
    assert client.post("/inicio/layout/", {"layout": "[]"}).status_code == 302


def test_tamanhos_mostram_mais_ou_menos(cliente, ana, cartoes):
    xp, _ = cartoes
    registrar_texto(ana, "tv 1200 em 12x", cartao_padrao=xp, agora=AGORA)
    pagina = cliente.get("/").content.decode()
    # Parcelas futuras: 3 meses no médio e 6 no grande (a página traz os dois, a tela mostra um).
    assert 'g-colunas so-m' in pagina and 'g-colunas g-colunas-6 so-g' in pagina
    # Fatura média ou grande lista todos os cartões.
    assert pagina.count('class="g-fatura-linha"') == 2 * 2
