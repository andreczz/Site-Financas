"""Etapa 6: correções, exclusões, estornos e alertas de meta."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError

from faturas.correcoes import (
    alerta_de_meta, confirmar_estorno, corrigir_compra, excluir_compra, excluir_estorno, registrar_estorno,
)
from faturas.models import Compra, Fatura, HistoricoCompra
from faturas.resumo import resumo_inicio
from faturas.servicos import cadastrar_cartao, registrar_texto
from nucleo.categorias import Categoria

pytestmark = pytest.mark.django_db
HOJE = date(2026, 12, 7)
AGORA = datetime(2026, 12, 7, 12, tzinfo=ZoneInfo("America/Sao_Paulo"))


# ---------- Alertas de meta ----------

@pytest.mark.parametrize("antes, depois, faixa, nivel", [
    (40000, 60000, 50, "aviso"),
    (60000, 80000, 75, "atencao"),
    (40000, 95000, 90, "atencao"),     # cruzou 50, 75 e 90: avisa a maior
    (95000, 100000, 100, "estourou"),
    (95000, 105000, 100, "estourou"),
    (110000, 120000, 100, "estourou"), # já estava acima: segue avisando
])
def test_alerta_quando_cruza_faixa(antes, depois, faixa, nivel):
    a = alerta_de_meta(antes, depois, 100000)
    assert (a.faixa, a.nivel) == (faixa, nivel)


def test_sem_alerta_sem_meta_ou_sem_cruzar():
    assert alerta_de_meta(10000, 20000, 100000) is None
    assert alerta_de_meta(60000, 70000, 100000) is None
    assert alerta_de_meta(10000, 200000, None) is None
    assert "Restam R$ 400,00" in alerta_de_meta(49000, 60000, 100000).texto


# ---------- Correção e exclusão ----------

@pytest.fixture
def ana():
    return get_user_model().objects.create_user("ana@exemplo.com", password="x")


@pytest.fixture
def xp(ana):
    return cadastrar_cartao(ana, apelido="xp", instituicao="XP", dia_fechamento=25, dia_vencimento=1, meta_centavos=100000)


def _compra(ana, xp, texto="videogame 600 em 3x"):
    return registrar_texto(ana, texto, cartao_padrao=xp, agora=AGORA).registradas[0].compra


def _fatura(xp, venc):
    return Fatura.objects.get(cartao=xp, vencimento=venc)


def test_corrigir_valor_e_parcelas_refaz_as_faturas(ana, xp):
    compra = _compra(ana, xp)
    mudancas = corrigir_compra(
        ana, compra, descricao="videogame", valor_centavos=50000, quantidade_parcelas=2,
        data_compra=HOJE, cartao=xp, categoria=Categoria("Games", "Consoles e acessórios"),
    )
    assert mudancas == ["Valor: R$ 600,00 → R$ 500,00", "Parcelas: 3x → 2x"]
    assert _fatura(xp, date(2027, 1, 1)).total_centavos() == 25000
    assert _fatura(xp, date(2027, 2, 1)).total_centavos() == 25000
    assert _fatura(xp, date(2027, 3, 1)).total_centavos() == 0
    assert HistoricoCompra.objects.get(compra=compra).acao == "correcao"


def test_corrigir_cartao_e_categoria(ana, xp):
    nu = cadastrar_cartao(ana, apelido="nubank", instituicao="Nubank", dia_fechamento=3, dia_vencimento=10)
    compra = _compra(ana, xp, "bar 80")
    corrigir_compra(ana, compra, descricao="bar", valor_centavos=8000, quantidade_parcelas=1, data_compra=HOJE,
                    cartao=nu, categoria=Categoria("Alimentação", "Restaurantes"))
    compra.refresh_from_db()
    assert (compra.cartao, compra.categoria, compra.subcategoria) == (nu, "Alimentação", "Restaurantes")
    assert compra.parcelas.get().fatura.cartao == nu


def test_excluir_tira_das_faturas_e_mantem_historico(ana, xp):
    compra = _compra(ana, xp)
    excluir_compra(ana, compra)
    compra.refresh_from_db()
    assert compra.cancelada_em and compra.parcelas.count() == 0
    assert _fatura(xp, date(2027, 1, 1)).total_centavos() == 0
    with pytest.raises(ValidationError):
        corrigir_compra(ana, compra, descricao="x", valor_centavos=100, quantidade_parcelas=1, data_compra=HOJE,
                        cartao=xp, categoria=Categoria("Games"))


def test_outra_pessoa_nao_corrige_nem_exclui(ana, xp):
    compra = _compra(ana, xp)
    beto = get_user_model().objects.create_user("beto@exemplo.com", password="x")
    with pytest.raises(PermissionDenied):
        excluir_compra(beto, compra)
    with pytest.raises(PermissionDenied):
        registrar_estorno(beto, compra, valor_centavos=100, confirmado_em=None)


# ---------- Estornos ----------

def test_estorno_pendente_nao_abate_e_confirmado_abate(ana, xp):
    compra = _compra(ana, xp, "tenis 300")
    estorno = registrar_estorno(ana, compra, valor_centavos=10000, confirmado_em=None)
    janeiro = _fatura(xp, date(2027, 1, 1))
    assert estorno.pendente and janeiro.total_centavos() == 30000
    assert resumo_inicio(ana, HOJE).estornos_pendentes == 1

    confirmar_estorno(ana, estorno, date(2026, 12, 10))
    assert janeiro.total_centavos() == 20000
    assert resumo_inicio(ana, HOJE).faturas[0].total == 20000


def test_estorno_cai_na_fatura_da_data_em_que_apareceu(ana, xp):
    compra = _compra(ana, xp, "tenis 300")
    e = registrar_estorno(ana, compra, valor_centavos=30000, confirmado_em=date(2026, 12, 26))
    assert e.fatura.vencimento == date(2027, 2, 1)  # depois do fechamento de 25/12
    assert _fatura(xp, date(2027, 1, 1)).total_centavos() == 30000


def test_estornos_nao_passam_do_valor_da_compra(ana, xp):
    compra = _compra(ana, xp, "tenis 300")
    registrar_estorno(ana, compra, valor_centavos=20000, confirmado_em=None)
    with pytest.raises(ValidationError):
        registrar_estorno(ana, compra, valor_centavos=10001, confirmado_em=None)
    with pytest.raises(ValidationError):  # corrigir para menos que o estornado
        corrigir_compra(ana, compra, descricao="tenis", valor_centavos=15000, quantidade_parcelas=1,
                        data_compra=HOJE, cartao=xp, categoria=Categoria("Roupas e acessórios"))
    with pytest.raises(ValidationError):  # excluir compra com estorno
        excluir_compra(ana, compra)


def test_remover_estorno(ana, xp):
    compra = _compra(ana, xp, "tenis 300")
    e = registrar_estorno(ana, compra, valor_centavos=30000, confirmado_em=HOJE)
    excluir_estorno(ana, e)
    assert _fatura(xp, date(2027, 1, 1)).total_centavos() == 30000
    assert compra.historico.count() == 2  # estorno registrado e removido


# ---------- Telas ----------

@pytest.fixture
def cliente(client, ana):
    client.force_login(ana)
    return client


def test_recibo_mostra_alerta_de_meta(cliente, ana, xp):
    cliente.post("/fatura/registrar/", {"texto": "notebook 950", "cartao": xp.pk, "fuso": ""})
    pagina = cliente.get("/fatura/").content.decode()
    assert "Você passou de 90% da meta. Restam R$ 50,00." in pagina


def test_tela_da_compra_e_acoes(cliente, ana, xp):
    compra = _compra(ana, xp)
    pagina = cliente.get(f"/fatura/compras/{compra.pk}/").content.decode()
    assert "Em quais faturas entra" in pagina and "Parcela 3/3" in pagina
    assert f"/fatura/compras/{compra.pk}/" in cliente.get("/fatura/").content.decode()  # linha da fatura leva à compra

    r = cliente.post(f"/fatura/compras/{compra.pk}/corrigir/", {
        "descricao": "videogame", "valor": "450", "quantidade_parcelas": "3", "data_compra": "2026-12-05",
        "cartao": xp.pk, "categoria": "Games — Consoles e acessórios",
    })
    assert r.status_code == 302
    compra.refresh_from_db()
    assert compra.valor_total_centavos == 45000

    cliente.post(f"/fatura/compras/{compra.pk}/estornar/", {"valor": "100", "situacao": "pendente"})
    assert "Estorno pendente" in cliente.get("/fatura/").content.decode()
    assert "1 estorno pendente" in cliente.get("/").content.decode()


def test_corrigir_recusa_data_futura(cliente, ana, xp):
    compra = _compra(ana, xp)
    r = cliente.post(f"/fatura/compras/{compra.pk}/corrigir/", {
        "descricao": "x", "valor": "10", "quantidade_parcelas": "1", "data_compra": "2099-01-01",
        "cartao": xp.pk, "categoria": "Games",
    })
    assert r.status_code == 200 and "não pode ser futura" in r.content.decode()


def test_compra_de_outra_pessoa_e_404(client, ana, xp):
    compra = _compra(ana, xp)
    beto = get_user_model().objects.create_user("beto@exemplo.com", password="x")
    client.force_login(beto)
    for url in ["", "corrigir/", "excluir/", "estornar/"]:
        assert client.get(f"/fatura/compras/{compra.pk}/{url}").status_code == 404
    assert client.post(f"/fatura/compras/{compra.pk}/excluir/").status_code == 404
    assert Compra.objects.get(pk=compra.pk).cancelada_em is None


def test_voltar_so_aceita_endereco_do_proprio_site(cliente, ana, xp):
    compra = _compra(ana, xp, "tenis 300")
    e = registrar_estorno(ana, compra, valor_centavos=100, confirmado_em=None)
    r = cliente.post(f"/fatura/estornos/{e.pk}/confirmar/", {"voltar": "//golpe.example/"})
    assert r["Location"] == f"/fatura/compras/{compra.pk}/"


def test_aviso_do_inicio_ambar_ate_99_e_vermelho_ao_passar(ana, xp):
    registrar_texto(ana, "notebook 950", cartao_padrao=xp, agora=AGORA)
    assert resumo_inicio(ana, HOJE).avisos == [("@xp já usou 95% da meta.", "atencao")]
    registrar_texto(ana, "mouse 100", cartao_padrao=xp, agora=AGORA)
    assert resumo_inicio(ana, HOJE).avisos == [("@xp passou da meta.", "estourou")]


def test_data_do_estorno_so_aparece_quando_ja_apareceu(cliente, ana, xp):
    compra = _compra(ana, xp)
    url = f"/fatura/compras/{compra.pk}/estornar/"
    html = cliente.get(url).content.decode()
    assert '<div data-situacao="apareceu" hidden>' in html
    assert "js/estorno.js" in html
    # Com "já apareceu" marcado e erro na data, o campo volta visível.
    resposta = cliente.post(url, {"valor": "100,00", "situacao": "apareceu", "data": "2999-01-01"})
    html = resposta.content.decode()
    assert '<div data-situacao="apareceu">' in html
    assert "A data não pode ser futura." in html
    # Pendente ignora qualquer data enviada.
    cliente.post(url, {"valor": "100,00", "situacao": "pendente", "data": "2020-01-01"})
    assert compra.estornos.get().pendente
