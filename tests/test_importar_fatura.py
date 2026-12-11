"""Importar a fatura em PDF do banco (cartão XP): leitura, conferência e gravação."""

from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile

from faturas.importacao import aplicar, planejar
from faturas.models import Compra, Fatura
from faturas.servicos import cadastrar_cartao, registrar_texto
from nucleo.fatura_pdf import ErroLeitura, extrair_texto, interpretar_xp, ler_fatura
from tests.apoio.fatura_xp import LINHAS_PADRAO, fatura_xp

NOV = date(2026, 11, 1)


# ---------- Leitura do PDF ----------

def test_le_o_pdf_com_senha():
    lida = ler_fatura(fatura_xp(), "12345")
    assert (lida.banco, lida.vencimento, lida.total_devido) == ("XP", NOV, 2853_78)
    assert [(l.descricao, l.valor_centavos, l.parcela, l.de) for l in lida.compras] == [
        ("MP *MERCADOLIVRE", 669_90, 5, 10), ("PETLOVE SAUD*PETL", 86_37, 4, 12), ("99*", 17_10, None, None),
        ("GRUPO MADERO", 85_35, None, None), ("MERCADOLIVRE*MERCADOLIVRE", 933_00, 1, 3),
        ("UBER * PENDING", 19_16, None, None), ("APPLE.COM/BILL", 1042_90, None, None),
    ]
    assert lida.compras[0].data == date(2026, 6, 1)
    # Pagamento fica de fora das compras; cabeçalho e subtotal repetidos não viram linha.
    assert [(c.descricao, c.valor_centavos) for c in lida.creditos] == [("PAGAMENTO RECEBIDO", -1200_00)]
    assert len(lida.linhas) == len(LINHAS_PADRAO)


def test_resumo_e_boleto_nao_viram_compra():
    # No PDF real, "Pagamento total" e "Total da fatura anterior" vinham logo depois da data
    # de vencimento e eram lidos como compras, somando R$ 16 mil numa fatura de R$ 5,6 mil.
    lida = ler_fatura(fatura_xp(), "12345")
    assert sum(l.valor_centavos for l in lida.compras) == lida.total_devido
    assert not any("Pagamento" in l.descricao or "Total" in l.descricao for l in lida.compras)
    texto_linha = ("Cartão XP\nVencimento 01/11/2026\n01/11/26 Pagamento total 5.634,19\n"
                   "01/06/26 LOJA 10,00 0,00\n")
    assert [l.descricao for l in interpretar_xp(texto_linha).compras] == ["LOJA"]


def test_texto_com_a_linha_inteira_junta():
    texto = ("Cartão XP\nVencimento 01/11/2026\nValor total devido 5.634,19\n"
             "01/06/26 MP *MERCADOLIVRE - Parcela 5/10 669,90 0,00\nSubtotal 5.634,19\n")
    lida = interpretar_xp(texto)
    assert [(l.descricao, l.parcela) for l in lida.compras] == [("MP *MERCADOLIVRE", 5)]


@pytest.mark.parametrize("conteudo, senha, mensagem", [
    (b"", "", "vazio"),
    (b"nao sou pdf", "", "não é um PDF"),
    (None, "", "tem senha"),
    (None, "errada", "não confere"),
])
def test_erros_de_leitura_explicam_o_que_fazer(conteudo, senha, mensagem):
    with pytest.raises(ErroLeitura, match=mensagem):
        extrair_texto(fatura_xp() if conteudo is None else conteudo, senha)


def test_pdf_sem_senha_tambem_funciona():
    assert ler_fatura(fatura_xp(senha=None), "").vencimento == NOV


def test_outro_banco_no_mesmo_jeito_tambem_e_lido():
    lida = interpretar_xp("Outro Banco\nData de vencimento: 10/01/2027\nTotal da fatura R$ 30,00\n"
                          "28/12 LOJA A R$ 10,00\n05/01 LOJA B PARC 02/03 20,00\n")
    assert lida.banco == "" and lida.total_devido == 30_00
    assert [(l.data, l.descricao, l.valor_centavos, l.parcela, l.de) for l in lida.compras] == [
        (date(2026, 12, 28), "LOJA A", 10_00, None, None),  # sem ano: dezembro é do ano anterior
        (date(2027, 1, 5), "LOJA B", 20_00, 2, 3),
    ]


@pytest.mark.parametrize("texto", [
    "Um PDF qualquer sem vencimento\n01/10/26 LOJA 10,00\n",
    "Vencimento 01/11/2026\nNenhuma linha de compra aqui\n",
])
def test_formato_desconhecido_avisa_que_nao_conseguiu_ler(texto):
    with pytest.raises(ErroLeitura, match="Não consegui ler as compras desse PDF"):
        interpretar_xp(texto)


# ---------- Conferência e gravação ----------

pytestmark_db = pytest.mark.django_db


@pytest.fixture
def ana(db):
    return get_user_model().objects.create_user("ana@exemplo.com", password="x")


@pytest.fixture
def xp(ana):
    # Fecha dia 25 e vence dia 1, como no arquivo (vencimento 01/11/2026).
    return cadastrar_cartao(ana, apelido="xp", instituicao="XP", dia_fechamento=25, dia_vencimento=1)


@pytestmark_db
def test_plano_marca_ja_registradas_e_aplicar_grava(ana, xp):
    # "99* 17,10" de 23/09 já estava no app (registrada em 24/09).
    from datetime import datetime
    from zoneinfo import ZoneInfo
    registrar_texto(ana, "corrida 17,10 24/09", cartao_padrao=xp,
                    agora=datetime(2026, 10, 20, 12, tzinfo=ZoneInfo("America/Sao_Paulo")), confirmar_antigas=True)
    plano = planejar(ana, xp, ler_fatura(fatura_xp(), "12345"))
    assert plano["vencimento"] == "2026-11-01"
    situacoes = {it["descricao"]: it["situacao"] for it in plano["itens"]}
    assert situacoes["99*"] == "registrada" and situacoes["GRUPO MADERO"] == "nova"

    novas = {it["i"] for it in plano["itens"] if it["situacao"] == "nova"}
    assert aplicar(ana, plano, novas) == 6
    nov = Fatura.objects.get(cartao=xp, vencimento=NOV)
    # O "99*" já registrado ficou na fatura de outubro (fechamento do app), então não entra de novo.
    assert nov.total_centavos() == 2853_78 - 17_10

    ml = Compra.objects.get(descricao="MP *MERCADOLIVRE")
    assert (ml.parcela_inicial, ml.quantidade_parcelas, ml.valor_total_centavos, ml.importada) == (5, 10, 6699_00, True)
    assert [(p.numero, p.fatura.vencimento) for p in ml.parcelas.order_by("numero")][:2] == [
        (5, NOV), (6, date(2026, 12, 1)),
    ]
    assert ml.parcelas.count() == 6  # da 5ª à 10ª; as anteriores ficam de fora
    nova_3x = Compra.objects.get(descricao="MERCADOLIVRE*MERCADOLIVRE")
    assert (nova_3x.parcela_inicial, nova_3x.quantidade_parcelas, nova_3x.parcelas.count()) == (1, 3, 3)
    assert nova_3x.parcelas.order_by("numero").first().fatura.vencimento == NOV


@pytestmark_db
def test_importar_substitui_o_valor_atual_da_fatura(ana):
    xp = cadastrar_cartao(ana, apelido="xp", instituicao="XP", dia_fechamento=25, dia_vencimento=1,
                          saldo_inicial_centavos=3000_00, saldo_inicial_referencia=date(2026, 10, 20))
    plano = planejar(ana, xp, ler_fatura(fatura_xp(), "12345"))
    assert plano["saldo_inicial"] == 3000_00
    aplicar(ana, plano, {it["i"] for it in plano["itens"]})
    nov = Fatura.objects.get(cartao=xp, vencimento=NOV)
    assert nov.saldo_inicial_centavos == 0 and nov.total_centavos() == 2853_78


@pytestmark_db
def test_cartao_com_outro_vencimento_e_recusado(ana):
    nu = cadastrar_cartao(ana, apelido="nu", instituicao="Nubank", dia_fechamento=3, dia_vencimento=10)
    with pytest.raises(ErroLeitura, match="No app, a fatura desse mês do @nu vence em 10/11/2026"):
        planejar(ana, nu, ler_fatura(fatura_xp(), "12345"))


@pytestmark_db
def test_datas_corrigidas_num_cartao_sem_compras_valem_para_tudo(ana):
    # O caso do teste real: cartão criado com datas erradas e corrigido em seguida.
    from faturas.servicos import personalizar_cartao
    xp = cadastrar_cartao(ana, apelido="xp", instituicao="XP", dia_fechamento=10, dia_vencimento=17)
    troca = personalizar_cartao(ana, xp, date(2026, 12, 11), dia_fechamento=25, dia_vencimento=1)
    assert troca.correcao and not xp.regras_antigas.exists()
    plano = planejar(ana, xp, ler_fatura(fatura_xp(), "12345"))
    assert plano["vencimento"] == "2026-11-01"


@pytestmark_db
def test_troca_de_datas_com_compras_explica_o_motivo(ana):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from faturas.servicos import personalizar_cartao
    xp = cadastrar_cartao(ana, apelido="xp", instituicao="XP", dia_fechamento=10, dia_vencimento=17)
    registrar_texto(ana, "mercado 50", cartao_padrao=xp, agora=datetime(2026, 12, 11, 12, tzinfo=ZoneInfo("America/Sao_Paulo")))
    troca = personalizar_cartao(ana, xp, date(2026, 12, 11), dia_fechamento=25, dia_vencimento=1)
    assert not troca.correcao and xp.regras_antigas.exists()
    with pytest.raises(ErroLeitura, match="vence em 17/11/2026, porque o cartão usava outras datas"):
        planejar(ana, xp, ler_fatura(fatura_xp(), "12345"))


# ---------- Telas ----------

@pytest.fixture
def cliente(client, ana):
    client.force_login(ana)
    return client


def _enviar(cliente, xp, senha="12345", pdf=None):
    arquivo = SimpleUploadedFile("Fatura.pdf", pdf or fatura_xp(), content_type="application/pdf")
    return cliente.post("/fatura/importar/", {"cartao": xp.pk, "arquivo": arquivo, "senha": senha})


@pytestmark_db
def test_fluxo_completo_pelas_telas(cliente, ana, xp):
    assert "Importar fatura do banco (PDF)" in cliente.get("/fatura/?cartao=xp").content.decode()
    resposta = _enviar(cliente, xp)
    assert resposta.status_code == 302 and resposta["Location"] == "/fatura/importar/conferir/"
    assert "12345" not in str(dict(cliente.session))  # a senha não vai para a sessão

    pagina = cliente.get("/fatura/importar/conferir/").content.decode()
    assert "01/11/2026" in pagina and "7 compras novas" in pagina
    assert "PAGAMENTO RECEBIDO" in pagina and "MP *MERCADOLIVRE" in pagina
    assert "entram da 5ª à 10ª" in pagina
    assert not Compra.objects.exists()  # nada é gravado antes de confirmar

    resposta = cliente.post("/fatura/importar/conferir/", {"itens": ["2", "3"]})
    assert resposta.status_code == 302 and "ref=2026-11" in resposta["Location"]
    assert sorted(Compra.objects.values_list("descricao", flat=True)) == ["99*", "GRUPO MADERO"]
    assert "importacao_fatura" not in cliente.session


@pytestmark_db
def test_senha_errada_mostra_o_erro_na_tela(cliente, xp):
    resposta = _enviar(cliente, xp, senha="000")
    assert resposta.status_code == 200
    assert "A senha do arquivo não confere" in resposta.content.decode()


@pytestmark_db
def test_cancelar_nao_grava(cliente, xp):
    _enviar(cliente, xp)
    cliente.post("/fatura/importar/conferir/", {"cancelar": "1"})
    assert not Compra.objects.exists()


@pytestmark_db
def test_outra_pessoa_nao_importa_no_meu_cartao(client, xp):
    beto = get_user_model().objects.create_user("beto@exemplo.com", password="x")
    client.force_login(beto)
    cadastrar_cartao(beto, apelido="dele", instituicao="XP", dia_fechamento=25, dia_vencimento=1)
    resposta = _enviar(client, xp)
    assert resposta.status_code == 200 and not Compra.objects.exists()
