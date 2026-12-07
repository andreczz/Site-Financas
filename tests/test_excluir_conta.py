from datetime import date, datetime, timezone

import pytest
from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model

from contas.exclusao import excluir_conta
from faturas.correcoes import registrar_estorno
from faturas.models import Cartao, Compra, Estorno, Fatura, HistoricoCompra, Parcela
from faturas.servicos import cadastrar_cartao, registrar_texto

pytestmark = pytest.mark.django_db
AGORA = datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc)


def _pessoa(email):
    usuario = get_user_model().objects.create_user(email, password="senha-forte-123")
    EmailAddress.objects.create(user=usuario, email=email, verified=True, primary=True)
    cartao = cadastrar_cartao(usuario, apelido="xp", instituicao="XP", dia_fechamento=25, dia_vencimento=1)
    compra = registrar_texto(usuario, "videogame 600 em 3x", cartao_padrao=cartao, agora=AGORA).registradas[0].compra
    registrar_estorno(usuario, compra, valor_centavos=10000, confirmado_em=date(2026, 12, 10))
    registrar_estorno(usuario, compra, valor_centavos=5000, confirmado_em=None)
    return usuario


def _contagens(usuario):
    usuario = getattr(usuario, "pk", usuario)  # aceita a pessoa ou só o id (depois de apagada)
    return {
        "cartoes": Cartao.objects.filter(usuario_id=usuario).count(),
        "compras": Compra.objects.filter(cartao__usuario_id=usuario).count(),
        "parcelas": Parcela.objects.filter(compra__cartao__usuario_id=usuario).count(),
        "estornos": Estorno.objects.filter(cartao__usuario_id=usuario).count(),
        "faturas": Fatura.objects.filter(cartao__usuario_id=usuario).count(),
        "historico": HistoricoCompra.objects.filter(compra__cartao__usuario_id=usuario).count(),
    }


def test_excluir_conta_apaga_tudo_da_pessoa_e_nada_de_outra():
    ana, beto = _pessoa("ana@exemplo.com"), _pessoa("beto@exemplo.com")
    do_beto, id_ana = _contagens(beto), ana.pk
    assert all(valor > 0 for valor in _contagens(ana).values())

    excluir_conta(ana)

    assert not get_user_model().objects.filter(email="ana@exemplo.com").exists()
    assert not EmailAddress.objects.filter(email="ana@exemplo.com").exists()
    assert _contagens(id_ana) == dict.fromkeys(do_beto, 0)
    assert _contagens(beto) == do_beto
    assert get_user_model().objects.filter(email="beto@exemplo.com").exists()


def test_excluir_conta_e_tudo_ou_nada(monkeypatch):
    ana = _pessoa("ana@exemplo.com")
    antes = _contagens(ana)

    def falha(self, *args, **kwargs):
        raise RuntimeError("falha no meio da exclusão")

    monkeypatch.setattr(get_user_model(), "delete", falha)
    with pytest.raises(RuntimeError):
        excluir_conta(ana)
    assert _contagens(ana) == antes  # nada foi apagado pela metade


@pytest.fixture
def cliente(client):
    ana = _pessoa("ana@exemplo.com")
    client.force_login(ana)
    client.ana = ana
    return client


def test_tela_exige_login(client):
    assert client.get("/conta/excluir/").status_code == 302


def test_tela_mostra_senha_e_confirmacao(cliente):
    html = cliente.get("/conta/excluir/").content.decode()
    assert 'name="senha"' in html and 'name="confirmacao"' in html
    assert 'href="/conta/excluir/"' in cliente.get("/conta/").content.decode()


@pytest.mark.parametrize("dados, erro", [
    ({"senha": "senha-errada", "confirmacao": "EXCLUIR"}, "Senha incorreta."),
    ({"senha": "senha-forte-123", "confirmacao": "talvez"}, "Digite a palavra EXCLUIR"),
    ({"senha": "", "confirmacao": "EXCLUIR"}, "obrigatório"),
])
def test_nao_exclui_sem_senha_certa_e_confirmacao(cliente, dados, erro):
    resposta = cliente.post("/conta/excluir/", dados)
    assert resposta.status_code == 200 and erro in resposta.content.decode()
    assert get_user_model().objects.filter(email="ana@exemplo.com").exists()
    assert _contagens(cliente.ana)["compras"] == 1


def test_exclui_e_desconecta(cliente):
    resposta = cliente.post("/conta/excluir/", {"senha": "senha-forte-123", "confirmacao": "excluir"}, follow=True)
    assert resposta.redirect_chain[-1][0] == "/"
    assert "foram excluídos" in resposta.content.decode()
    assert not get_user_model().objects.filter(email="ana@exemplo.com").exists()
    assert cliente.get("/conta/").status_code == 302  # já não está conectada


def test_conta_sem_senha_so_pede_a_palavra(client):
    usuario = get_user_model().objects.create_user("social@exemplo.com")  # sem senha (login social)
    client.force_login(usuario)
    assert 'name="senha"' not in client.get("/conta/excluir/").content.decode()
    client.post("/conta/excluir/", {"confirmacao": "EXCLUIR"})
    assert not get_user_model().objects.filter(email="social@exemplo.com").exists()


def test_so_exclui_a_propria_conta(cliente):
    beto = _pessoa("beto@exemplo.com")
    cliente.post("/conta/excluir/", {"senha": "senha-forte-123", "confirmacao": "EXCLUIR", "usuario": beto.pk})
    assert get_user_model().objects.filter(pk=beto.pk).exists()
