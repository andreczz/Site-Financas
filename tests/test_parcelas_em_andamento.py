"""Parcelas em andamento: compra parcelada feita antes de usar o app."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from faturas.correcoes import corrigir_parcelas_em_andamento, excluir_compra, registrar_estorno
from faturas.models import Compra, Fatura
from faturas.servicos import cadastrar_cartao, registrar_parcelas_em_andamento, registrar_texto
from nucleo.categorias import Categoria
from nucleo.ciclos import Ciclo, ConfigCartao
from nucleo.interpretador import interpretar_linha
from nucleo.parcelas import ParcelamentoInvalido, gerar_parcelas_em_andamento

HOJE = date(2026, 12, 7)  # xp fecha dia 25 e vence dia 1: a fatura aberta é a de janeiro
AGORA = datetime(2026, 12, 7, 12, tzinfo=ZoneInfo("America/Sao_Paulo"))
JAN = date(2027, 1, 1)


# ---------- Cálculo ----------

def test_gera_so_as_parcelas_que_faltam():
    cfg = ConfigCartao(dia_fechamento=25, dia_vencimento=1)
    parcelas = gerar_parcelas_em_andamento(cfg, Ciclo(date(2026, 12, 25), JAN), 100_00, 3, 4)
    assert [(p.numero, p.ciclo.vencimento, p.valor_centavos) for p in parcelas] == [
        (3, JAN, 100_00), (4, date(2027, 2, 1), 100_00),
    ]


@pytest.mark.parametrize("atual, total", [(1, 4), (5, 4), (2, 49), (2, 1)])
def test_recusa_parcelas_impossiveis(atual, total):
    cfg = ConfigCartao(dia_fechamento=25, dia_vencimento=1)
    with pytest.raises(ParcelamentoInvalido):
        gerar_parcelas_em_andamento(cfg, Ciclo(date(2026, 12, 25), JAN), 100_00, atual, total)


# ---------- Texto ----------

@pytest.mark.parametrize("texto", ["relógio 100 parcela 3/4", "relógio parcela 3 de 4 100", "Relógio 100 PARCELAS 3/4"])
def test_atalho_por_texto(texto):
    c = interpretar_linha(texto, HOJE)
    assert (c.descricao.lower(), c.valor_centavos, c.parcela_atual, c.parcelas) == ("relógio", 100_00, 3, 4)


@pytest.mark.parametrize("texto, motivo", [
    ("relógio 100 parcela 1/4", "1ª parcela"),
    ("relógio 100 parcela 5/4", "parcela 3/4"),
    ("relógio 100 parcela 3/4 15/10", "não levam data"),
    ("relógio 100 parcela 3/4 em 4x", "não os dois"),
])
def test_atalho_por_texto_recusa(texto, motivo):
    with pytest.raises(ValueError, match=motivo):
        interpretar_linha(texto, HOJE)


def test_data_comum_continua_funcionando():
    assert interpretar_linha("pizza 40 03/12", HOJE).data_compra == date(2026, 12, 3)


# ---------- Gravação ----------

pytestmark_db = pytest.mark.django_db


@pytest.fixture
def ana(db):
    return get_user_model().objects.create_user("ana@exemplo.com", password="x")


@pytest.fixture
def xp(ana):
    return cadastrar_cartao(ana, apelido="xp", instituicao="XP", dia_fechamento=25, dia_vencimento=1)


def _relogio(ana, xp, **extra):
    dados = dict(descricao="relógio", valor_parcela_centavos=100_00, parcela_atual=3, total_parcelas=4, hoje=HOJE)
    dados.update(extra)
    return registrar_parcelas_em_andamento(ana, xp, **dados).compra


def _faturas(compra):
    return [(p.numero, p.fatura.vencimento, p.valor_centavos) for p in compra.parcelas.order_by("numero")]


@pytestmark_db
def test_grava_da_fatura_aberta_em_diante(ana, xp):
    compra = _relogio(ana, xp)
    assert _faturas(compra) == [(3, JAN, 100_00), (4, date(2027, 2, 1), 100_00)]
    assert (compra.valor_total_centavos, compra.parcela_inicial, compra.em_andamento) == (400_00, 3, True)
    assert compra.categoria  # categoria automática pela descrição
    # Nada entra nas faturas que já passaram.
    assert not Fatura.objects.filter(cartao=xp, vencimento__lt=JAN).exists()


@pytestmark_db
def test_parcela_vista_na_fatura_que_ja_fechou(ana, xp):
    compra = _relogio(ana, xp, na_fatura_fechada=True)
    assert _faturas(compra) == [(3, date(2026, 12, 1), 100_00), (4, JAN, 100_00)]


@pytestmark_db
def test_pelo_texto(ana, xp):
    r = registrar_texto(ana, "relógio 100 parcela 3/4", cartao_padrao=xp, agora=AGORA)
    assert not r.erros
    assert _faturas(r.registradas[0].compra) == [(3, JAN, 100_00), (4, date(2027, 2, 1), 100_00)]


@pytestmark_db
def test_corrigir_mantem_a_fatura_de_partida(ana, xp):
    compra = _relogio(ana, xp)
    mudancas = corrigir_parcelas_em_andamento(
        ana, compra, descricao="relógio", valor_parcela_centavos=120_00, total_parcelas=5,
        categoria=Categoria("Roupas e acessórios"),
    )
    assert "Valor da parcela: R$ 100,00 → R$ 120,00" in mudancas
    compra.refresh_from_db()
    assert _faturas(compra) == [(3, JAN, 120_00), (4, date(2027, 2, 1), 120_00), (5, date(2027, 3, 1), 120_00)]
    with pytest.raises(ValidationError):
        corrigir_parcelas_em_andamento(ana, compra, descricao="relógio", valor_parcela_centavos=120_00,
                                       total_parcelas=2, categoria=Categoria("Roupas e acessórios"))


@pytestmark_db
def test_estorno_e_exclusao_funcionam(ana, xp):
    compra = _relogio(ana, xp)
    registrar_estorno(ana, compra, valor_centavos=400_00, confirmado_em=None)  # pode estornar a compra toda
    outra = _relogio(ana, xp, descricao="fone")
    excluir_compra(ana, outra)
    assert Compra.objects.get(pk=outra.pk).parcelas.count() == 0


@pytestmark_db
def test_outra_pessoa_nao_usa_meu_cartao(ana, xp):
    beto = get_user_model().objects.create_user("beto@exemplo.com", password="x")
    with pytest.raises(Exception):
        _relogio(beto, xp)


# ---------- Telas ----------

@pytest.fixture
def cliente(client, ana):
    client.force_login(ana)
    return client


@pytestmark_db
def test_tela_cadastra_e_lista(cliente, xp):
    url = "/fatura/cartoes/parcelas-em-andamento/"
    resposta = cliente.post(url, {
        "cartao": xp.pk, "descricao": "relógio", "valor_parcela": "100", "parcela_atual": "3",
        "total_parcelas": "4", "fatura": "aberta",
    })
    assert resposta.status_code == 302
    pagina = cliente.get(resposta["Location"]).content.decode()
    assert "relógio: 2 parcelas de R$ 100,00 cadastradas, da 3ª à 4ª." in pagina
    assert "Já cadastradas" in pagina and "faltam 2" in pagina


@pytestmark_db
def test_tela_recusa_parcela_maior_que_o_total(cliente, xp):
    resposta = cliente.post("/fatura/cartoes/parcelas-em-andamento/", {
        "cartao": xp.pk, "descricao": "relógio", "valor_parcela": "100", "parcela_atual": "5",
        "total_parcelas": "4", "fatura": "aberta",
    })
    assert resposta.status_code == 200
    assert "não pode passar do total" in resposta.content.decode()
    assert not Compra.objects.exists()


@pytestmark_db
def test_tela_da_compra_e_correcao(cliente, ana, xp):
    compra = _relogio(ana, xp)
    pagina = cliente.get(f"/fatura/compras/{compra.pk}/").content.decode()
    assert "Antes de usar o app" in pagina and "a partir da parcela 3" in pagina
    form = cliente.get(f"/fatura/compras/{compra.pk}/corrigir/").content.decode()
    assert "Valor da parcela" in form and "Data da compra" not in form
    resposta = cliente.post(f"/fatura/compras/{compra.pk}/corrigir/", {
        "descricao": "relógio", "valor_parcela": "90", "total_parcelas": "4",
        "categoria": form.split('selected>')[0].rsplit('value="', 1)[1].split('"')[0],
    })
    assert resposta.status_code == 302
    compra.refresh_from_db()
    assert compra.valor_parcela_centavos == 90_00


@pytestmark_db
def test_cartoes_tem_o_botao(cliente, xp):
    assert "/fatura/cartoes/parcelas-em-andamento/" in cliente.get("/fatura/cartoes/").content.decode()
