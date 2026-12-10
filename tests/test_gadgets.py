"""Início personalizável: ordem, tamanho e visibilidade dos gadgets, salvos na conta."""

import json
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model

from faturas.resumo import resumo_inicio
from faturas.servicos import cadastrar_cartao, registrar_texto
from paginas.gadgets import montar_gadgets, validar_layout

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


# ---------- Regras ----------

def test_pequeno_sozinho_nao_estica(ana, cartoes):
    na_tela, _ = montar_gadgets(resumo_inicio(ana, HOJE), {"gadgets": ["vencimento", "faturas"]})
    assert [g.tamanho for g in na_tela] == ["p", "m"]


def _na_tela(gadgets):
    return [(g.id, g.tamanho) for g in gadgets]


def test_padrao_e_layout_salvo(ana, cartoes):
    xp, nu = cartoes
    resumo = resumo_inicio(ana, HOJE)
    na_tela, galeria = montar_gadgets(resumo, [])
    assert _na_tela(na_tela) == [
        (f"fatura-{xp.pk}", "p"), (f"fatura-{nu.pk}", "p"),
        ("vencimentos", "m"), (f"parcelas-{xp.pk}", "m"), (f"parcelas-{nu.pk}", "m"),
    ]
    # A galeria tem todos os gadgets; os que já estão na tela ficam com a vaga vazia.
    assert [g.titulo for g in galeria] == ["Faturas", "Vencimentos", "Parcelas futuras"]
    # Botões de cartão: "Todos" quando há widget de todos os cartões, depois cada cartão.
    assert [texto for _, texto, _ in galeria[0].opcoes] == ["Todos", "@xp", "@nubank"]
    assert galeria[1].opcoes == []  # vencimentos não dependem de cartão
    assert [g.id for g in galeria[0].gadgets] == [f"fatura-{xp.pk}", f"fatura-{nu.pk}", "faturas", "faturas-detalhe"]
    assert not galeria[0].todos_na_tela
    # Parcelas futuras: todos os cartões e cada cartão, nos três tamanhos (do menor ao maior).
    parcelas = galeria[2].gadgets
    assert [(g.chave_cartao, g.tamanho) for g in parcelas if g.chave_cartao == str(xp.pk)] == [
        (str(xp.pk), "p"), (str(xp.pk), "m"), (str(xp.pk), "g"),
    ]
    assert [g.rotulo for g in parcelas if g.chave_cartao == "todos"] == [
        "Parcelas do próximo mês", "Parcelas futuras", "Parcelas futuras, 6 meses",
    ]
    assert len(parcelas) == 9

    salvo = {"gadgets": [{"id": f"parcelas-6-{xp.pk}"}, {"id": f"fatura-{nu.pk}", "col": 2}, {"id": "cartao-apagado"},
                         {"id": "vencimento", "col": 1}, {"id": "faturas", "col": 2}]}
    na_tela, _ = montar_gadgets(resumo, salvo)
    # O lado só vale para os pequenos.
    assert [g.col for g in na_tela] == [None, 2, 1, None]
    assert _na_tela(na_tela) == [
        (f"parcelas-6-{xp.pk}", "g"), (f"fatura-{nu.pk}", "p"), ("vencimento", "p"), ("faturas", "m"),
    ]
    # Tudo removido: o Início fica só com o Registro rápido.
    assert montar_gadgets(resumo, {"gadgets": []})[0] == []
    # Formato antigo ou estragado: volta ao padrão.
    assert len(montar_gadgets(resumo, [{"id": "futuras"}])[0]) == 5
    # Layout salvo com o widget de parcelas de antes (todos os cartões): vira um por cartão.
    na_tela, _ = montar_gadgets(resumo, {"gadgets": [{"id": "vencimento"}, {"id": "parcelas"}]})
    assert _na_tela(na_tela) == [("vencimento", "p"), (f"parcelas-{xp.pk}", "m"), (f"parcelas-{nu.pk}", "m")]


@pytest.mark.parametrize("dados", [
    "texto", [1], ["parcelas"], [{"id": "parcelas"}, {"id": "parcelas"}], [{"id": "fatura-999999"}],
    [{"id": "nao-existe"}], [{"id": "parcelas", "col": 2}], [{"id": "vencimento", "col": 3}],
    [{"id": "vencimento", "col": True}], [{"id": "vencimento", "lado": 1}],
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
    assert ">Editar<" in pagina.replace("</svg>", ">") and "Adicionar widget" in pagina
    # Na tela, o nome é "widget" (por dentro o código continua chamando de gadget).
    textos = re.sub(r"<[^>]+>", " ", pagina)
    assert "gadget" not in textos.lower()
    assert "inicio-personalizar.js" in pagina
    # Na tela: 2 faturas, vencimentos e as parcelas de cada cartão. Na galeria: os outros 11.
    assert pagina.count('data-gadget="') == 5 + 11
    assert "Agenda de vencimentos" in pagina and "Parcelas futuras, 6 meses @nubank" in pagina


def test_salvar_e_restaurar(cliente, ana, cartoes):
    xp, nu = cartoes
    itens = [{"id": "agenda"}, {"id": f"fatura-{xp.pk}", "col": 2}, {"id": f"parcelas-mes-{nu.pk}", "col": 1}]
    assert cliente.post("/inicio/layout/", {"layout": json.dumps(itens)}).status_code == 200
    ana.refresh_from_db()
    assert ana.layout_inicio == {"gadgets": itens}
    pagina = cliente.get("/").content.decode()
    tela = pagina.split("data-galeria")[0]
    assert f'class="gadget tam-p col-2" data-gadget="fatura-{xp.pk}"' in tela
    assert tela.index('data-gadget="agenda"') < tela.index(f'data-gadget="fatura-{xp.pk}"')
    assert f'data-gadget="fatura-{nu.pk}"' not in tela  # removido da tela, mas está na galeria
    assert f'data-gadget="fatura-{nu.pk}"' in pagina

    assert cliente.post("/inicio/layout/", {"restaurar": "1"}).status_code == 200
    ana.refresh_from_db()
    assert ana.layout_inicio == []


def test_salvar_recusa_dados_ruins_e_cartao_de_outra_pessoa(cliente, ana, cartoes):
    beto = get_user_model().objects.create_user("beto@exemplo.com", password="x")
    dele = cadastrar_cartao(beto, apelido="dele", instituicao="XP", dia_fechamento=25, dia_vencimento=1)
    for dados in ("{", json.dumps([{"id": f"fatura-{dele.pk}"}])):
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
    cliente.post("/inicio/layout/", {"layout": json.dumps(
        [{"id": f"parcelas-{xp.pk}"}, {"id": f"parcelas-6-{xp.pk}"}, {"id": "faturas-detalhe"}])})
    pagina = cliente.get("/").content.decode()
    assert f'class="gadget tam-m" data-gadget="parcelas-{xp.pk}"' in pagina
    assert f'class="gadget tam-g" data-gadget="parcelas-6-{xp.pk}"' in pagina
    assert pagina.count('class="g-fatura-linha"') >= 2


def test_parcelas_futuras_separadas_por_cartao(cliente, ana, cartoes):
    xp, nu = cartoes
    registrar_texto(ana, "tv 1200 em 12x", cartao_padrao=xp, agora=AGORA)
    registrar_texto(ana, "fone 300 em 3x @nubank", cartao_padrao=xp, agora=AGORA)
    resumo = resumo_inicio(ana, HOJE)
    f_xp, f_nu = resumo.faturas
    assert (f_xp.total_futuro, f_nu.total_futuro) == (1100_00, 200_00)
    # Cada cartão conta a partir do mês seguinte à sua fatura aberta (xp vence em jan, nubank em jan).
    assert [(m.rotulo, m.total) for m in f_nu.meses_curtos] == [("fev", 100_00), ("mar", 100_00), ("abr", 0)]
    tela = cliente.get("/").content.decode().split("data-galeria")[0]
    bloco_nu = tela.split(f'data-gadget="parcelas-{nu.pk}"')[1]
    assert "@nubank" in bloco_nu.split("</section>")[0] and "R$ 200,00" in bloco_nu.split("</section>")[0]


def test_parcelas_de_todos_os_cartoes_mostram_cada_cartao(cliente, ana, cartoes):
    xp, nu = cartoes
    registrar_texto(ana, "tv 1200 em 12x", cartao_padrao=xp, agora=AGORA)
    registrar_texto(ana, "fone 300 em 3x @nubank", cartao_padrao=xp, agora=AGORA)
    fev = resumo_inicio(ana, HOJE).meses_futuros[0]
    assert {(c.apelido, v) for c, v in fev.por_cartao} == {("xp", 100_00), ("nubank", 100_00)}
    cliente.post("/inicio/layout/", {"layout": json.dumps([{"id": "parcelas-todos"}])})
    tela = cliente.get("/").content.decode().split("data-galeria")[0]
    assert "{#" not in tela and "#}" not in tela  # comentário do template não vaza para a tela
    assert "Todos os cartões" in tela and "@nubank <span>R$ 100,00</span>" in tela
    # Nos widgets de um cartão só, os meses não repetem o cartão.
    cliente.post("/inicio/layout/", {"layout": json.dumps([{"id": f"parcelas-{xp.pk}"}])})
    assert 'class="g-mes-cartoes"' not in cliente.get("/").content.decode().split("data-galeria")[0]
