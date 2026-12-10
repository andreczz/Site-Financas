"""Início com os resumos (gadgets, fase A)."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model

from faturas.resumo import resumo_inicio
from faturas.servicos import cadastrar_cartao, registrar_texto

pytestmark = pytest.mark.django_db
HOJE = date(2026, 12, 7)
AGORA = datetime(2026, 12, 7, 12, tzinfo=ZoneInfo("America/Sao_Paulo"))


@pytest.fixture
def ana():
    return get_user_model().objects.create_user("ana@exemplo.com", password="x")


def _cartoes(ana):
    xp = cadastrar_cartao(ana, apelido="xp", instituicao="XP", dia_fechamento=25, dia_vencimento=1,
                          meta_centavos=200000, saldo_inicial_centavos=120000, saldo_inicial_referencia=HOJE)
    nu = cadastrar_cartao(ana, apelido="nubank", instituicao="Nubank", dia_fechamento=3, dia_vencimento=10)
    registrar_texto(ana, "videogame 600 em 3x\nuber 35", cartao_padrao=xp, agora=AGORA)
    registrar_texto(ana, "farmacia 200", cartao_padrao=nu, agora=AGORA)
    return xp, nu


def test_resumo_soma_faturas_abertas_e_parcelas_futuras(ana):
    xp, nu = _cartoes(ana)
    r = resumo_inicio(ana, HOJE)
    totais = {f.cartao.apelido: f.total for f in r.faturas}
    assert totais == {"xp": 120000 + 20000 + 3500, "nubank": 20000}
    assert r.total_aberto == 163500
    xp_resumo = next(f for f in r.faturas if f.cartao == xp)
    assert (xp_resumo.meta_percentual, xp_resumo.nivel, xp_resumo.dias_fechamento) == (71, "", 18)
    # Videogame: 200 em fev e 200 em mar.
    assert [(m.rotulo, m.total, m.altura_curta) for m in r.meses_curtos] == [("fev", 20000, 10), ("mar", 20000, 10), ("abr", 0, 0)]
    assert [m.rotulo for m in r.meses_futuros] == ["fev", "mar", "abr", "mai", "jun", "jul"]
    assert r.total_futuro == 40000
    assert [v.data for v in r.vencimentos] == [date(2027, 1, 1), date(2027, 1, 10)]


def test_fatura_fechada_ainda_nao_paga_aparece_nos_vencimentos(ana):
    nu = cadastrar_cartao(ana, apelido="nubank", instituicao="Nubank", dia_fechamento=3, dia_vencimento=10)
    registrar_texto(ana, "mercado 100 01/12", cartao_padrao=nu, agora=AGORA, confirmar_antigas=True)  # fechou 03/12, vence 10/12
    r = resumo_inicio(ana, HOJE)
    assert [(v.data, v.fechada, v.total) for v in r.vencimentos] == [
        (date(2026, 12, 10), True, 10000), (date(2027, 1, 10), False, 0),
    ]


def test_tela_inicio_logado(client, ana):
    _cartoes(ana)
    client.force_login(ana)
    pagina = client.get("/").content.decode()
    for trecho in ["Registro rápido", "Próximos vencimentos", "Parcelas futuras", "R$ 1.635,00", "@nubank", 'class="g-col h-10"']:
        assert trecho in pagina
    assert 'aria-current="page"' in pagina and "Início</a>" in pagina


def test_inicio_sem_cartao_convida_a_cadastrar(client, ana):
    client.force_login(ana)
    pagina = client.get("/").content.decode()
    assert "Cadastrar cartão" in pagina and "Registro rápido" not in pagina


def test_inicio_mostra_so_os_cartoes_da_pessoa(client, ana):
    beto = get_user_model().objects.create_user("beto@exemplo.com", password="x")
    cadastrar_cartao(beto, apelido="segredo", instituicao="Inter", dia_fechamento=5, dia_vencimento=12)
    _cartoes(ana)
    client.force_login(ana)
    assert "@segredo" not in client.get("/").content.decode()
