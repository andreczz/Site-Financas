from datetime import date

import pytest

from nucleo.categorias import NAO_CATEGORIZADO, categorizar
from nucleo.ciclos import ConfigCartao, ConfiguracaoInvalida, enquadrar_compra
from nucleo.dinheiro import ValorInvalido, formatar_brl, texto_para_centavos
from nucleo.interpretador import interpretar
from nucleo.parcelas import ParcelamentoInvalido, dividir_em_parcelas, gerar_parcelas

HOJE = date(2026, 12, 6)
CARTAO = ConfigCartao(dia_fechamento=25, dia_vencimento=1)


# ---------- Valores ----------

@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("27,90", 2790), ("150", 15000), ("39.90", 3990), ("R$ 50", 5000),
        ("1.234,56", 123456), ("1.234", 123400), ("100 reais", 10000), ("0,5", 50),
    ],
)
def test_texto_para_centavos(texto, esperado):
    assert texto_para_centavos(texto) == esperado


@pytest.mark.parametrize("texto", ["", "abc", "0", "1,2,3", "2.000.000,00"])
def test_valores_invalidos(texto):
    with pytest.raises(ValorInvalido):
        texto_para_centavos(texto)


def test_formatar_brl():
    assert formatar_brl(123456) == "R$ 1.234,56"
    assert formatar_brl(5) == "R$ 0,05"
    assert formatar_brl(-10000) == "-R$ 100,00"


# ---------- Interpretação ----------

def test_exemplos_do_enunciado():
    texto = "R$ 50 iFood\n100 reais videogame\nUber 27,90\nNetflix 39,90\nMercado 150\nRestaurante 80"
    r = interpretar(texto, HOJE)
    assert r.erros == []
    resumo = [(c.descricao, c.valor_centavos, str(c.categoria)) for c in r.compras]
    assert resumo == [
        ("iFood", 5000, "Alimentação — Delivery"),
        ("videogame", 10000, "Games — Consoles e acessórios"),
        ("Uber", 2790, "Transporte — Uber e 99"),
        ("Netflix", 3990, "Assinaturas e serviços digitais"),
        ("Mercado", 15000, "Alimentação — Supermercado"),
        ("Restaurante", 8000, "Alimentação — Restaurantes"),
    ]
    assert all(c.data_compra == HOJE and c.parcelas == 1 for c in r.compras)


def test_parcelado_data_e_cartao():
    r = interpretar("Comprei um videogame de R$ 600 em 3x 02/12 @Nubank", HOJE)
    c = r.compras[0]
    assert (c.descricao, c.valor_centavos, c.parcelas) == ("videogame", 60000, 3)
    assert c.data_compra == date(2026, 12, 2)
    assert c.apelido_cartao == "nubank"


def test_datas_relativas_e_ano_anterior():
    assert interpretar("pizza 40 ontem", HOJE).compras[0].data_compra == date(2026, 12, 5)
    # Em janeiro, '28/12' significa dezembro do ano anterior.
    r = interpretar("hotel 500 28/12", date(2027, 1, 3))
    assert r.compras[0].data_compra == date(2026, 12, 28)


def test_separador_ponto_e_virgula():
    r = interpretar("uber 20; ifood 35,50", HOJE)
    assert [c.valor_centavos for c in r.compras] == [2000, 3550]


def test_numero_dentro_de_palavra_nao_e_valor():
    c = interpretar("ps5 3.500,00", HOJE).compras[0]
    assert (c.descricao, c.valor_centavos) == ("ps5", 350000)


@pytest.mark.parametrize(
    "linha, trecho_do_erro",
    [
        ("mercado", "valor"),
        ("150", "descrição"),
        ("fifa 25 300", "mais de um número"),
        ("mercado 50 31/02", "Data inválida"),
        ("mercado 50 10/12/2026", "futura"),
    ],
)
def test_erros_sao_explicitos(linha, trecho_do_erro):
    r = interpretar(linha, HOJE)
    assert r.compras == []
    assert trecho_do_erro in r.erros[0].motivo


def test_linha_com_erro_nao_impede_as_outras():
    r = interpretar("uber 20\nalgo sem valor\nifood 30", HOJE)
    assert len(r.compras) == 2 and len(r.erros) == 1


def test_exemplos_reais_do_usuario():
    r = interpretar("40 uber\nuber 40\nFarmacia 200\nR$ 30 mercado\nbebida 200", HOJE)
    assert r.erros == []
    assert [(c.valor_centavos, str(c.categoria)) for c in r.compras] == [
        (4000, "Transporte — Uber e 99"),
        (4000, "Transporte — Uber e 99"),
        (20000, "Saúde"),
        (3000, "Alimentação — Supermercado"),
        (20000, "Entretenimento e lazer"),
    ]


def test_duplicidade_na_mesma_mensagem_e_sinalizada():
    r = interpretar("40 uber\nUber 40\nifood 30", HOJE)
    assert r.grupos_duplicados() == [[0, 1]]


def test_compras_diferentes_nao_sao_duplicadas():
    r = interpretar("uber 15\nuber 16\nuber 15 ontem\nuber 15 @xp", HOJE)
    assert r.grupos_duplicados() == []


# ---------- Categorias ----------

def test_categorias_mais_especificas_vencem():
    assert str(categorizar("Xbox Game Pass")) == "Games — Assinaturas de jogos"
    assert str(categorizar("Xbox")) == "Games — Consoles e acessórios"
    assert str(categorizar("Farmácia São João")) == "Saúde"
    assert str(categorizar("Bar do Zé")) == "Entretenimento e lazer"
    assert categorizar("coisa estranha") == NAO_CATEGORIZADO


# ---------- Ciclos ----------

def test_compra_antes_do_fechamento_vai_para_fatura_do_mes():
    e = enquadrar_compra(CARTAO, date(2026, 12, 6))
    assert e.ciclo.fechamento == date(2026, 12, 25)
    assert e.ciclo.vencimento == date(2027, 1, 1)
    assert e.ciclo.referencia == "01/2027"
    assert not e.duvida_fechamento


def test_compra_no_dia_do_fechamento_e_sinalizada():
    e = enquadrar_compra(CARTAO, date(2026, 12, 25))
    assert e.ciclo.vencimento == date(2027, 2, 1)
    assert e.duvida_fechamento


def test_cartao_em_que_dia_do_fechamento_entra_na_fatura_atual():
    cfg = ConfigCartao(dia_fechamento=25, dia_vencimento=1, fechamento_vai_para_seguinte=False)
    e = enquadrar_compra(cfg, date(2026, 12, 25))
    assert e.ciclo.vencimento == date(2027, 1, 1)
    assert e.duvida_fechamento
    # Um dia depois, já vai para a seguinte.
    assert enquadrar_compra(cfg, date(2026, 12, 26)).ciclo.vencimento == date(2027, 2, 1)


def test_vencimento_no_mesmo_mes_do_fechamento():
    cfg = ConfigCartao(dia_fechamento=3, dia_vencimento=10)
    e = enquadrar_compra(cfg, date(2026, 12, 6))
    assert (e.ciclo.fechamento, e.ciclo.vencimento) == (date(2027, 1, 3), date(2027, 1, 10))


def test_dia_31_em_fevereiro():
    cfg = ConfigCartao(dia_fechamento=31, dia_vencimento=10)
    e = enquadrar_compra(cfg, date(2027, 2, 10))
    assert e.ciclo.fechamento == date(2027, 2, 28)


def test_configuracao_invalida():
    with pytest.raises(ConfiguracaoInvalida):
        ConfigCartao(dia_fechamento=0, dia_vencimento=10)


# ---------- Parcelas ----------

def test_divisao_nao_perde_centavos():
    assert dividir_em_parcelas(10000, 3) == [3334, 3333, 3333]
    assert sum(dividir_em_parcelas(99999, 7)) == 99999


def test_videogame_600_em_3x():
    parcelas = gerar_parcelas(CARTAO, date(2026, 12, 6), 60000, 3)
    assert [p.valor_centavos for p in parcelas] == [20000, 20000, 20000]
    assert [p.ciclo.referencia for p in parcelas] == ["01/2027", "02/2027", "03/2027"]
    assert sum(p.valor_centavos for p in parcelas[1:]) == 40000  # comprometido no futuro


@pytest.mark.parametrize("total, qtd", [(100, 0), (100, 49), (2, 3)])
def test_parcelamento_invalido(total, qtd):
    with pytest.raises(ParcelamentoInvalido):
        dividir_em_parcelas(total, qtd)
