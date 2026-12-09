"""Testes de cartões, faturas e registro de compras (etapa 4)."""

from datetime import UTC, date, datetime

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction

from faturas.models import MAX_CARTOES_POR_USUARIO, Cartao, Compra, Fatura, Parcela
from faturas.servicos import cadastrar_cartao, definir_cartao_padrao, registrar_texto

pytestmark = pytest.mark.django_db

# 6/12/2026 às 15h em Brasília.
AGORA = datetime(2026, 12, 6, 18, 0, tzinfo=UTC)


@pytest.fixture
def ana():
    return get_user_model().objects.create_user("ana@exemplo.com", password="x")


@pytest.fixture
def beto():
    return get_user_model().objects.create_user("beto@exemplo.com", password="x")


def novo_cartao(usuario, apelido="xp", **extras):
    dados = {"instituicao": "XP", "dia_fechamento": 25, "dia_vencimento": 1} | extras
    return cadastrar_cartao(usuario, apelido=apelido, **dados)


# ---------- Cartões ----------

def test_primeiro_cartao_vira_padrao_e_o_padrao_pode_mudar(ana):
    xp = novo_cartao(ana, "xp")
    nubank = novo_cartao(ana, "nubank")
    assert Cartao.objects.get(pk=xp.pk).padrao
    assert not Cartao.objects.get(pk=nubank.pk).padrao

    definir_cartao_padrao(ana, nubank)
    assert list(Cartao.objects.do_usuario(ana).filter(padrao=True)) == [nubank]


def test_apelido_e_normalizado_e_unico_por_pessoa(ana, beto):
    assert novo_cartao(ana, "XP Black").apelido == "xp-black"
    with pytest.raises(ValidationError):
        novo_cartao(ana, "xp-black")
    novo_cartao(beto, "xp-black")  # outra pessoa pode usar o mesmo apelido


@pytest.mark.parametrize("dias", [{"dia_fechamento": 0}, {"dia_vencimento": 32}])
def test_dias_invalidos_sao_recusados(ana, dias):
    with pytest.raises(ValidationError):
        novo_cartao(ana, **dias)


def test_limite_de_cartoes_por_conta(ana):
    for i in range(MAX_CARTOES_POR_USUARIO):
        novo_cartao(ana, f"c{i}")
    with pytest.raises(ValidationError):
        novo_cartao(ana, "excedente")


def test_saldo_inicial_entra_na_fatura_da_data_de_referencia(ana):
    cartao = novo_cartao(ana, saldo_inicial_centavos=120000, saldo_inicial_referencia=date(2026, 12, 6))
    fatura = Fatura.objects.get(cartao=cartao)
    assert fatura.vencimento == date(2027, 1, 1)
    assert fatura.total_centavos() == 120000


# ---------- Registro de compras ----------

def test_exemplo_do_enunciado_fatura_1200_mais_ifood_50(ana):
    novo_cartao(ana, saldo_inicial_centavos=120000, saldo_inicial_referencia=date(2026, 12, 1))
    r = registrar_texto(ana, "R$ 50 iFood", agora=AGORA)
    reg = r.registradas[0]
    assert (reg.total_fatura_antes, reg.valor_nesta_fatura, reg.total_fatura_depois) == (120000, 5000, 125000)
    assert reg.compra.categoria == "Alimentação" and reg.compra.subcategoria == "Delivery"
    assert reg.compra.data_compra == date(2026, 12, 6)


def test_videogame_600_em_3x(ana):
    novo_cartao(ana)
    reg = registrar_texto(ana, "videogame 600 em 3x", agora=AGORA).registradas[0]
    assert reg.valor_nesta_fatura == 20000
    assert reg.comprometido_futuro == 40000
    parcelas = Parcela.objects.filter(compra=reg.compra).select_related("fatura")
    assert [(p.numero, p.valor_centavos, f"{p.fatura.vencimento:%m/%Y}") for p in parcelas] == [
        (1, 20000, "01/2027"), (2, 20000, "02/2027"), (3, 20000, "03/2027"),
    ]


def test_varias_compras_e_linha_com_erro(ana):
    novo_cartao(ana)
    r = registrar_texto(ana, "uber 27,90\nalgo sem valor\nmercado 150", agora=AGORA)
    assert len(r.registradas) == 2 and len(r.erros) == 1
    assert Compra.objects.do_usuario(ana).count() == 2


def test_apelido_escolhe_o_cartao(ana):
    novo_cartao(ana, "xp")
    nubank = novo_cartao(ana, "nubank")
    reg = registrar_texto(ana, "mercado 150 @Nubank", agora=AGORA).registradas[0]
    assert reg.compra.cartao == nubank


def test_apelido_inexistente_vira_erro_e_nao_grava(ana):
    novo_cartao(ana)
    r = registrar_texto(ana, "mercado 150 @itau", agora=AGORA)
    assert r.registradas == [] and "@itau" in r.erros[0].motivo


def test_sem_cartao_cadastrado_pede_cadastro(ana):
    r = registrar_texto(ana, "uber 20", agora=AGORA)
    assert r.registradas == [] and "Cadastre um cartão" in r.erros[0].motivo


def test_dia_do_fechamento_segue_a_configuracao_do_cartao(ana):
    novo_cartao(ana, "seguinte")
    novo_cartao(ana, "atual", compras_no_dia_do_fechamento=Cartao.NoDiaDoFechamento.ATUAL)
    r = registrar_texto(ana, "uber 20 25/11 @seguinte\nuber 20 25/11 @atual", agora=AGORA, confirmar_antigas=True)
    a, b = r.registradas
    assert a.fatura.vencimento == date(2027, 1, 1) and a.compra.duvida_fechamento
    assert b.fatura.vencimento == date(2026, 12, 1) and b.compra.duvida_fechamento


# ---------- Duplicidade ----------

def test_duplicidade_na_mesma_mensagem_nao_grava_ate_confirmar(ana):
    novo_cartao(ana)
    r = registrar_texto(ana, "uber 15\nUber 15", agora=AGORA)
    assert r.precisa_confirmar and r.registradas == []
    assert Compra.objects.do_usuario(ana).count() == 0

    r = registrar_texto(ana, "uber 15\nUber 15", agora=AGORA, confirmar_duplicadas=True)
    assert len(r.registradas) == 2


def test_mesma_compra_em_mensagens_separadas_sao_duas_compras(ana):
    novo_cartao(ana)
    registrar_texto(ana, "uber 15", agora=AGORA)
    r = registrar_texto(ana, "uber 15", agora=AGORA)
    assert not r.precisa_confirmar
    assert Compra.objects.do_usuario(ana).count() == 2


# ---------- Data pelo fuso do usuário ----------

def test_data_da_compra_usa_o_fuso_da_pessoa(ana):
    novo_cartao(ana)
    meia_noite_utc = datetime(2026, 12, 7, 2, 0, tzinfo=UTC)  # 23h do dia 6 em Brasília
    assert registrar_texto(ana, "pizza 40", agora=meia_noite_utc).registradas[0].compra.data_compra == date(2026, 12, 6)

    ana.fuso_horario = "Asia/Tokyo"
    ana.save()
    assert registrar_texto(ana, "ramen 40", agora=meia_noite_utc).registradas[0].compra.data_compra == date(2026, 12, 7)


def test_fuso_invalido_e_recusado(ana):
    ana.fuso_horario = "Marte/Olympus"
    with pytest.raises(ValidationError):
        ana.full_clean()


# ---------- Isolamento entre usuários ----------

def test_um_usuario_nao_alcanca_cartao_de_outro(ana, beto):
    cartao_ana = novo_cartao(ana, "xp")
    novo_cartao(beto, "nubank")
    # Beto tenta usar o apelido da Ana: não encontra.
    r = registrar_texto(beto, "mercado 100 @xp", agora=AGORA)
    assert r.registradas == []
    # Beto tenta forçar o cartão da Ana como padrão: bloqueado.
    with pytest.raises(PermissionDenied):
        registrar_texto(beto, "mercado 100", cartao_padrao=cartao_ana, agora=AGORA)
    with pytest.raises(PermissionDenied):
        definir_cartao_padrao(beto, cartao_ana)
    assert Compra.objects.do_usuario(ana).count() == 0


def test_consultas_so_trazem_dados_do_proprio_usuario(ana, beto):
    novo_cartao(ana)
    novo_cartao(beto)
    registrar_texto(ana, "uber 10", agora=AGORA)
    registrar_texto(beto, "uber 20\nifood 30", agora=AGORA)
    assert Compra.objects.do_usuario(ana).count() == 1
    assert Compra.objects.do_usuario(beto).count() == 2
    assert Fatura.objects.do_usuario(ana).count() == 1
    assert all(c.usuario == ana for c in Cartao.objects.do_usuario(ana))


# ---------- Limites e integridade ----------

def test_mensagem_grande_demais_e_recusada(ana):
    novo_cartao(ana)
    assert registrar_texto(ana, "a" * 5001, agora=AGORA).erros
    assert registrar_texto(ana, "\n".join(f"uber {i + 1}" for i in range(51)), agora=AGORA).registradas == []


def test_banco_recusa_valores_negativos_mesmo_fora_do_site(ana):
    novo_cartao(ana)
    compra = registrar_texto(ana, "uber 10", agora=AGORA).registradas[0].compra
    with pytest.raises(IntegrityError), transaction.atomic():
        Parcela.objects.filter(compra=compra).update(valor_centavos=-100)
