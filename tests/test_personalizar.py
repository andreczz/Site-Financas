"""Personalizar cartão: bancos e cores, fechamento por dias antes e troca de datas."""

from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from faturas.bancos import classes_visuais, deduzir_banco
from faturas.models import Cartao, Fatura, RegraAnterior
from faturas.servicos import cadastrar_cartao, personalizar_cartao, registrar_texto
from nucleo.ciclos import ConfigCartao, Linha, RegraAntiga, ciclo_posterior, enquadrar_compra
from nucleo.parcelas import gerar_parcelas

HOJE = date(2026, 12, 7)


# ---------- Núcleo: fechamento X dias antes do vencimento ----------

def test_fechamento_dias_antes_muda_conforme_o_mes():
    cfg = ConfigCartao(None, 5, dias_antes_vencimento=8)
    fechamentos = [ciclo_posterior(cfg, enquadrar_compra(cfg, date(2026, 11, 20)).ciclo, i).fechamento for i in range(3)]
    # Vencimentos 05/12, 05/01, 05/02 (dezembro e janeiro têm 31 dias)
    assert fechamentos == [date(2026, 11, 27), date(2026, 12, 28), date(2027, 1, 28)]
    marco = ciclo_posterior(cfg, enquadrar_compra(cfg, date(2027, 2, 10)).ciclo, 0)
    assert (marco.fechamento, marco.vencimento) == (date(2027, 2, 25), date(2027, 3, 5))  # fevereiro tem 28


def test_compra_no_dia_do_fechamento_dias_antes():
    cfg = ConfigCartao(None, 10, dias_antes_vencimento=8)
    e = enquadrar_compra(cfg, date(2027, 1, 2))
    assert e.duvida_fechamento and e.ciclo.vencimento == date(2027, 2, 10)


# ---------- Núcleo: troca de datas ----------

XP = ConfigCartao(25, 1)
ABERTA = enquadrar_compra(XP, HOJE).ciclo          # fecha 25/12, vence 01/01
LINHA = Linha(ConfigCartao(3, 15), [RegraAntiga(XP, ABERTA)])


@pytest.mark.parametrize("dia, vencimento", [
    (date(2026, 12, 24), date(2027, 1, 1)),    # antes da troca: regra antiga
    (date(2026, 12, 26), date(2027, 2, 15)),   # ciclo de transição (40 dias, nunca 1 ou 2)
    (date(2027, 2, 2), date(2027, 2, 15)),
    (date(2027, 2, 4), date(2027, 3, 15)),     # regra nova
])
def test_troca_de_datas_vale_a_partir_da_fatura_seguinte(dia, vencimento):
    assert LINHA.enquadrar(dia).ciclo.vencimento == vencimento


def test_navegar_pelas_faturas_atravessa_a_troca():
    seguinte = LINHA.deslocar(ABERTA, 2)
    assert seguinte.vencimento == date(2027, 3, 15)
    assert LINHA.deslocar(seguinte, -2) == ABERTA


def test_parcelas_atravessam_a_troca():
    parcelas = gerar_parcelas(LINHA, date(2026, 12, 20), 30000, 3)
    assert [p.ciclo.vencimento for p in parcelas] == [date(2027, 1, 1), date(2027, 2, 15), date(2027, 3, 15)]


# ---------- Bancos e cores ----------

@pytest.mark.parametrize("texto, chave", [
    ("Nubank", "nubank"), ("Banco Inter", "inter"), ("XP", "xp"), ("Itaú", "itau"),
    ("Banco do Brasil", "bb"), ("Cooperativa Local", "outro"),
])
def test_deduzir_banco(texto, chave):
    assert deduzir_banco(texto) == chave


def test_classes_visuais():
    assert classes_visuais("nubank", "", "pontos") == "cor-nubank tex-pontos"
    assert classes_visuais("nubank", "vinho", "lisa") == "cor-vinho tex-lisa"
    assert classes_visuais("bb", "", "lisa") == "cor-bb tex-lisa claro"
    assert classes_visuais("inventado", "<x>", "<y>") == "cor-outro tex-lisa"


# ---------- Serviço: personalizar ----------

pytestmark_db = pytest.mark.django_db


@pytest.fixture
def ana(db):
    return get_user_model().objects.create_user("ana@exemplo.com", password="x")


def _xp(usuario):
    return cadastrar_cartao(usuario, apelido="xp", instituicao="XP", dia_fechamento=25, dia_vencimento=1)


def _agora(dia):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    return datetime(dia.year, dia.month, dia.day, 12, tzinfo=ZoneInfo("America/Sao_Paulo"))


@pytest.mark.django_db
def test_troca_de_datas_remaneja_parcelas_futuras_e_mantem_a_fatura_aberta(ana):
    xp = _xp(ana)
    registrar_texto(ana, "videogame 600 em 3x", cartao_padrao=xp, agora=_agora(HOJE))
    troca = personalizar_cartao(ana, xp, HOJE, dia_fechamento=3, dia_vencimento=15)

    assert troca.primeira_nova.vencimento == date(2027, 2, 15)
    vencimentos = list(Fatura.objects.filter(cartao=xp).values_list("vencimento", flat=True))
    assert vencimentos == [date(2027, 1, 1), date(2027, 2, 15), date(2027, 3, 15)]
    assert RegraAnterior.objects.filter(cartao=xp).count() == 1

    # Compra nova depois do fechamento antigo cai na fatura de transição, que já existia.
    registrar_texto(ana, "uber 20 26/12", cartao_padrao=xp, agora=_agora(date(2026, 12, 27)))
    assert Fatura.objects.filter(cartao=xp).count() == 3
    # Compra com data antiga ainda segue as datas antigas.
    r = registrar_texto(ana, "uber 10 20/12", cartao_padrao=xp, agora=_agora(date(2026, 12, 27)))
    assert r.registradas[0].fatura.vencimento == date(2027, 1, 1)


@pytest.mark.django_db
def test_trocar_duas_vezes_na_mesma_fatura_nao_duplica_historico(ana):
    xp = _xp(ana)
    registrar_texto(ana, "mercado 50", cartao_padrao=xp)  # com compra, é troca do banco
    personalizar_cartao(ana, xp, HOJE, dia_fechamento=3, dia_vencimento=15)
    personalizar_cartao(ana, xp, HOJE, dia_fechamento=None, dias_antes_vencimento=7, dia_vencimento=15)
    xp.refresh_from_db()
    assert RegraAnterior.objects.filter(cartao=xp).count() == 1
    assert (xp.dia_fechamento, xp.dias_antes_vencimento) == (None, 7)


@pytest.mark.django_db
def test_so_aparencia_nao_mexe_nas_datas(ana):
    xp = _xp(ana)
    assert personalizar_cartao(ana, xp, HOJE, cor="vinho", textura="pontos", apelido="XP Black") is None
    xp.refresh_from_db()
    assert (xp.apelido, xp.cor, xp.textura) == ("xp-black", "vinho", "pontos")
    assert not RegraAnterior.objects.exists()


@pytest.mark.django_db
def test_apelido_repetido_e_cartao_alheio_sao_recusados(ana):
    xp = _xp(ana)
    cadastrar_cartao(ana, apelido="nubank", instituicao="Nubank", dia_fechamento=3, dia_vencimento=10)
    with pytest.raises(ValidationError):
        personalizar_cartao(ana, xp, HOJE, apelido="nubank")
    beto = get_user_model().objects.create_user("beto@exemplo.com", password="x")
    from django.core.exceptions import PermissionDenied
    with pytest.raises(PermissionDenied):
        personalizar_cartao(beto, xp, HOJE, cor="vinho")


# ---------- Telas ----------

@pytest.fixture
def cliente_ana(client, ana):
    client.force_login(ana)
    return client


@pytest.mark.django_db
def test_cadastrar_cartao_com_fechamento_dias_antes(cliente_ana, ana):
    resposta = cliente_ana.post("/fatura/cartoes/novo/", {
        "apelido": "inter", "banco": "inter", "tipo_fechamento": "antes", "dias_antes_vencimento": "7",
        "dia_vencimento": "15", "compras_no_dia_do_fechamento": "seguinte",
    })
    assert resposta.status_code == 302
    c = Cartao.objects.get(usuario=ana)
    assert (c.banco, c.instituicao, c.dia_fechamento, c.dias_antes_vencimento) == ("inter", "Inter", None, 7)


@pytest.mark.django_db
def test_banco_outro_pede_o_nome(cliente_ana):
    resposta = cliente_ana.post("/fatura/cartoes/novo/", {
        "apelido": "coop", "banco": "outro", "tipo_fechamento": "dia", "dia_fechamento": "5",
        "dia_vencimento": "15", "compras_no_dia_do_fechamento": "seguinte",
    })
    assert resposta.status_code == 200 and "Escreva o nome do banco" in resposta.content.decode()


@pytest.mark.django_db
def test_tela_personalizar_salva_e_avisa_quando_as_datas_mudam(cliente_ana, ana):
    xp = _xp(ana)
    registrar_texto(ana, "mercado 50", cartao_padrao=xp)
    pagina = cliente_ana.get(f"/fatura/cartoes/{xp.pk}/editar/").content.decode()
    assert "Personalizar cartão" in pagina and "Aparência" in pagina and 'id="previa-cartao"' in pagina
    resposta = cliente_ana.post(f"/fatura/cartoes/{xp.pk}/editar/", {
        "apelido": "xp", "banco": "xp", "tipo_fechamento": "dia", "dia_fechamento": "3", "dia_vencimento": "15",
        "compras_no_dia_do_fechamento": "seguinte", "cor": "azul", "textura": "pontos", "meta": "", "limite": "",
    }, follow=True)
    texto = resposta.content.decode()
    assert "As novas datas valem a partir da fatura de" in texto
    assert "cor-azul tex-pontos" in texto


# ---------- Aviso dinâmico da troca de datas ----------

@pytest.mark.django_db
def test_simulacao_diz_a_partir_de_qual_fatura_as_datas_valem(cliente_ana, ana, monkeypatch):
    # Exemplo do André: em fevereiro, fatura vencendo dia 10, troca para dia 20 -> vale a partir de março.
    import faturas.views as v
    monkeypatch.setattr(v, "hoje_do_usuario", lambda usuario: date(2027, 2, 1))
    c = cadastrar_cartao(ana, apelido="nu", instituicao="Nubank", dia_fechamento=3, dia_vencimento=10)
    registrar_texto(ana, "mercado 50", cartao_padrao=c)
    url = f"/fatura/cartoes/{c.pk}/simular-datas/"
    texto = cliente_ana.get(url, {
        "tipo_fechamento": "dia", "dia_fechamento": "3", "dia_vencimento": "20",
        "compras_no_dia_do_fechamento": "seguinte",
    }).json()["texto"]
    assert "a partir da fatura de março, que vence em 20/03/2027" in texto
    assert "vence em 10/02/2027" in texto  # a fatura aberta não muda

    sem_mudanca = cliente_ana.get(url, {"tipo_fechamento": "dia", "dia_fechamento": "3", "dia_vencimento": "10"}).json()
    assert "próxima fatura" in sem_mudanca["texto"]
    invalido = cliente_ana.get(url, {"tipo_fechamento": "dia", "dia_fechamento": "99", "dia_vencimento": "x"})
    assert invalido.status_code == 200 and "próxima fatura" in invalido.json()["texto"]


@pytest.mark.django_db
def test_simulacao_bate_com_a_troca_gravada(ana):
    from faturas.servicos import simular_troca
    xp = _xp(ana)
    previsto = simular_troca(xp, HOJE, ConfigCartao(10, 20))
    gravado = personalizar_cartao(ana, xp, HOJE, dia_fechamento=10, dia_vencimento=20)
    assert previsto == gravado


@pytest.mark.django_db
def test_simulacao_de_cartao_alheio_e_404(client, ana):
    xp = _xp(ana)
    beto = get_user_model().objects.create_user("beto@exemplo.com", password="x")
    client.force_login(beto)
    assert client.get(f"/fatura/cartoes/{xp.pk}/simular-datas/").status_code == 404


@pytest.mark.django_db
def test_botao_de_informacao_explica_os_tipos_de_fechamento(cliente_ana):
    pagina = cliente_ana.get("/fatura/cartoes/novo/").content.decode()
    assert 'class="info"' in pagina and "Num dia fixo do mês:" in pagina and "Alguns dias antes do vencimento:" in pagina


@pytest.mark.django_db
def test_cartao_sem_compras_corrige_as_datas_e_avisa(cliente_ana, ana):
    xp = _xp(ana)
    texto = cliente_ana.get(f"/fatura/cartoes/{xp.pk}/simular-datas/", {
        "tipo_fechamento": "dia", "dia_fechamento": "3", "dia_vencimento": "15",
        "compras_no_dia_do_fechamento": "seguinte",
    }).json()["texto"]
    assert "ainda não tem compras" in texto and "todas as faturas" in texto
    resposta = cliente_ana.post(f"/fatura/cartoes/{xp.pk}/editar/", {
        "apelido": "xp", "banco": "xp", "tipo_fechamento": "dia", "dia_fechamento": "3", "dia_vencimento": "15",
        "compras_no_dia_do_fechamento": "seguinte", "cor": "azul", "textura": "pontos", "meta": "", "limite": "",
    }, follow=True)
    assert "as novas datas valem para todas as faturas" in resposta.content.decode()
    assert not RegraAnterior.objects.filter(cartao=xp).exists()


@pytest.mark.django_db
def test_correcao_leva_junto_a_fatura_com_valor_atual(ana):
    xp = cadastrar_cartao(ana, apelido="xp", instituicao="XP", dia_fechamento=10, dia_vencimento=17,
                          saldo_inicial_centavos=500_00, saldo_inicial_referencia=HOJE)
    personalizar_cartao(ana, xp, HOJE, dia_fechamento=25, dia_vencimento=1)
    xp.refresh_from_db()
    aberta = xp.linha.enquadrar(HOJE).ciclo
    fatura = Fatura.objects.get(cartao=xp)
    assert (fatura.vencimento, fatura.saldo_inicial_centavos) == (aberta.vencimento, 500_00)


# ---------- Excluir cartão ----------

@pytest.mark.django_db
def test_excluir_cartao_apaga_tudo_dele_e_troca_o_padrao(cliente_ana, ana):
    from faturas.correcoes import registrar_estorno
    from faturas.models import Compra, Estorno, Parcela
    xp = _xp(ana)
    nu = cadastrar_cartao(ana, apelido="nu", instituicao="Nubank", dia_fechamento=3, dia_vencimento=10)
    from faturas.servicos import definir_cartao_padrao
    definir_cartao_padrao(ana, xp)
    compra = registrar_texto(ana, "tv 1200 em 3x", cartao_padrao=xp).registradas[0].compra
    registrar_texto(ana, "pizza 40 @nu", cartao_padrao=xp)
    registrar_estorno(ana, compra, valor_centavos=100_00, confirmado_em=None)
    personalizar_cartao(ana, xp, HOJE, dia_fechamento=3, dia_vencimento=15)  # cria regra antiga

    assert "Excluir cartão" in cliente_ana.get(f"/fatura/cartoes/{xp.pk}/editar/").content.decode()
    pagina = cliente_ana.get(f"/fatura/cartoes/{xp.pk}/excluir/").content.decode()
    assert "1 compra" in pagina and "cartão padrão" in pagina
    resposta = cliente_ana.post(f"/fatura/cartoes/{xp.pk}/excluir/", follow=True)
    assert "Cartão @xp excluído" in resposta.content.decode()

    assert not Cartao.objects.filter(pk=xp.pk).exists()
    assert not Fatura.objects.filter(cartao_id=xp.pk).exists()
    assert not RegraAnterior.objects.filter(cartao_id=xp.pk).exists()
    assert not Estorno.objects.exists()
    assert list(Compra.objects.values_list("descricao", flat=True)) == ["pizza"]  # o outro cartão fica
    assert Parcela.objects.count() == 1
    nu.refresh_from_db()
    assert nu.padrao


@pytest.mark.django_db
def test_nao_exclui_cartao_de_outra_pessoa(client, ana):
    xp = _xp(ana)
    beto = get_user_model().objects.create_user("beto@exemplo.com", password="x")
    client.force_login(beto)
    assert client.post(f"/fatura/cartoes/{xp.pk}/excluir/").status_code == 404
    assert Cartao.objects.filter(pk=xp.pk).exists()
