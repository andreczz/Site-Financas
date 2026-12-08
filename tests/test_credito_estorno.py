"""Estorno maior que a fatura: a fatura zera e a sobra vira crédito para as seguintes."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model

from faturas.correcoes import excluir_estorno, registrar_estorno
from faturas.models import Fatura
from faturas.resumo import resumo_inicio
from faturas.servicos import cadastrar_cartao, registrar_texto
from nucleo.creditos import SaldoFatura, aplicar_creditos

HOJE = date(2026, 12, 7)
AGORA = datetime(2026, 12, 7, 12, tzinfo=ZoneInfo("America/Sao_Paulo"))
MAR, ABR, MAI = date(2027, 3, 1), date(2027, 4, 1), date(2027, 5, 1)


# ---------- Cálculo puro ----------

def test_exemplo_de_marco_abril_e_maio():
    saldos = aplicar_creditos({(1, MAR): 300_00 - 500_00, (1, ABR): 150_00, (1, MAI): 400_00})
    assert saldos[(1, MAR)] == SaldoFatura(bruto=-200_00, credito_anterior=0, total=0, credito_seguinte=200_00)
    assert saldos[(1, ABR)] == SaldoFatura(bruto=150_00, credito_anterior=200_00, total=0, credito_seguinte=50_00)
    assert saldos[(1, MAI)] == SaldoFatura(bruto=400_00, credito_anterior=50_00, total=350_00, credito_seguinte=0)


def test_credito_nao_passa_de_um_cartao_para_outro():
    saldos = aplicar_creditos({(1, MAR): -100_00, (2, ABR): 80_00})
    assert saldos[(2, ABR)].total == 80_00


def test_sem_estorno_grande_nada_muda():
    saldos = aplicar_creditos({(1, MAR): 300_00, (1, ABR): 0})
    assert [s.total for s in saldos.values()] == [300_00, 0]
    assert all(s.credito_seguinte == 0 for s in saldos.values())


# ---------- Com o banco de dados ----------

pytestmark_db = pytest.mark.django_db


@pytest.fixture
def ana(db):
    return get_user_model().objects.create_user("ana@exemplo.com", password="x")


@pytest.fixture
def xp(ana):
    # Fecha dia 25, vence dia 1. Em 07/12/2026 a fatura aberta é a de janeiro.
    return cadastrar_cartao(ana, apelido="xp", instituicao="XP", dia_fechamento=25, dia_vencimento=1)


@pytest.fixture
def cenario(ana, xp):
    """Celular de R$ 500 em janeiro e TV de R$ 300 em 3x (R$ 100 em jan, fev e mar).
    O celular é devolvido e o estorno aparece em 26/12, na fatura de fevereiro."""
    celular = registrar_texto(ana, "celular 500", cartao_padrao=xp, agora=AGORA).registradas[0].compra
    registrar_texto(ana, "tv 300 em 3x", cartao_padrao=xp, agora=AGORA)
    estorno = registrar_estorno(ana, celular, valor_centavos=500_00, confirmado_em=date(2026, 12, 26))
    return estorno


def _total(xp, ano, mes):
    return Fatura.objects.get(cartao=xp, vencimento=date(ano, mes, 1)).total_centavos()


@pytestmark_db
def test_fatura_zera_e_credito_segue_para_as_proximas(xp, cenario):
    assert _total(xp, 2027, 1) == 600_00  # a fatura da compra não muda
    assert _total(xp, 2027, 2) == 0       # R$ 100 − R$ 500: zera, sobram R$ 400
    assert _total(xp, 2027, 3) == 0       # R$ 100 − R$ 400: zera, sobram R$ 300
    assert Fatura.objects.get(cartao=xp, vencimento=date(2027, 2, 1)).total_bruto_centavos() == -400_00


@pytestmark_db
def test_remover_o_estorno_desfaz_o_credito(ana, xp, cenario):
    excluir_estorno(ana, cenario)
    assert (_total(xp, 2027, 2), _total(xp, 2027, 3)) == (100_00, 100_00)


@pytestmark_db
def test_inicio_nunca_mostra_valor_negativo(ana, xp, cenario):
    resumo = resumo_inicio(ana, HOJE)
    assert resumo.faturas[0].total == 600_00
    assert all(m.total >= 0 for m in resumo.meses_futuros)
    assert resumo.total_futuro == 0


@pytestmark_db
def test_tela_da_fatura_mostra_o_credito(client, ana, xp, cenario):
    client.force_login(ana)
    fevereiro = client.get("/fatura/?cartao=xp&ref=2027-02").content.decode()
    assert "Crédito para a próxima fatura" in fevereiro and "R$ 400,00" in fevereiro
    assert "−R$" not in fevereiro.split("ext-total")[1].split("</p>")[0]  # total sem sinal de menos

    marco = client.get("/fatura/?cartao=xp&ref=2027-03").content.decode()
    assert "Crédito da fatura anterior" in marco and "−R$ 400,00" in marco
    assert "R$ 300,00" in marco

    # Abril não tem fatura gravada, mas recebe o crédito que sobrou.
    abril = client.get("/fatura/?cartao=xp&ref=2027-04").content.decode()
    assert "Crédito da fatura anterior" in abril and "Crédito para a próxima fatura" in abril


@pytestmark_db
def test_fatura_sem_credito_nao_mostra_as_linhas(client, ana, xp):
    registrar_texto(ana, "bar 80", cartao_padrao=xp, agora=AGORA)
    client.force_login(ana)
    pagina = client.get("/fatura/?cartao=xp").content.decode()
    assert "Crédito da fatura" not in pagina and "Crédito para a próxima" not in pagina
