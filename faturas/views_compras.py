"""Telas de uma compra: detalhes, correção, exclusão e estornos.

Segurança: toda compra e todo estorno vêm de `do_usuario(request.user)`;
um id de outra pessoa dá 404.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from nucleo.dinheiro import formatar_brl

from .correcoes import (
    confirmar_estorno, corrigir_compra, corrigir_parcelas_em_andamento, excluir_compra, excluir_estorno, registrar_estorno, total_estornado,
)
from .forms import CorrigirCompraForm, CorrigirParcelasEmAndamentoForm, EstornoForm
from .models import Compra, Estorno
from .servicos import hoje_do_usuario
from .views import _copiar_erros


def _compra(request, pk) -> Compra:
    return get_object_or_404(Compra.objects.do_usuario(request.user).select_related("cartao"), pk=pk)


def _voltar_para_fatura(compra: Compra) -> str:
    return f"{reverse('faturas:painel')}?cartao={compra.cartao.apelido}"


@login_required
def detalhe(request, pk):
    compra = _compra(request, pk)
    parcelas = compra.parcelas.select_related("fatura").order_by("numero")
    estornado = total_estornado(compra)
    return render(request, "faturas/compra.html", {
        "compra": compra,
        "parcelas": parcelas,
        "estornos": compra.estornos.select_related("fatura"),
        "estornado": estornado,
        "pode_estornar": not compra.cancelada_em and estornado < compra.valor_total_centavos,
        "historico": compra.historico.all()[:20],
    })


@login_required
@require_http_methods(["GET", "POST"])
def corrigir(request, pk):
    compra = _compra(request, pk)
    if compra.cancelada_em:
        return redirect("faturas:compra", pk=compra.pk)
    if compra.em_andamento:
        return _corrigir_em_andamento(request, compra)
    hoje = hoje_do_usuario(request.user)
    form = CorrigirCompraForm(request.POST or None, usuario=request.user, compra=compra, hoje=hoje)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            mudancas = corrigir_compra(
                request.user, compra, descricao=d["descricao"], valor_centavos=d["valor"],
                quantidade_parcelas=d["quantidade_parcelas"], data_compra=d["data_compra"],
                cartao=d["cartao"], categoria=d["categoria"],
            )
        except ValidationError as erro:
            _copiar_erros(form, erro)
        else:
            messages.success(request, "Compra corrigida." if mudancas else "Nada mudou.")
            return redirect("faturas:compra", pk=compra.pk)
    return render(request, "faturas/compra_corrigir.html", {"compra": compra, "form": form})


def _corrigir_em_andamento(request, compra):
    form = CorrigirParcelasEmAndamentoForm(request.POST or None, compra=compra)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            mudancas = corrigir_parcelas_em_andamento(
                request.user, compra, descricao=d["descricao"], valor_parcela_centavos=d["valor_parcela"],
                total_parcelas=d["total_parcelas"], categoria=d["categoria"],
            )
        except ValidationError as erro:
            _copiar_erros(form, erro)
        else:
            messages.success(request, "Compra corrigida." if mudancas else "Nada mudou.")
            return redirect("faturas:compra", pk=compra.pk)
    return render(request, "faturas/compra_corrigir.html", {"compra": compra, "form": form, "em_andamento": True})


@login_required
@require_http_methods(["GET", "POST"])
def excluir(request, pk):
    compra = _compra(request, pk)
    if request.method == "POST":
        try:
            excluir_compra(request.user, compra)
        except ValidationError as erro:
            messages.error(request, " ".join(erro.messages))
            return redirect("faturas:compra", pk=compra.pk)
        messages.success(request, f"Compra “{compra.descricao}” excluída. Ela continua no histórico.")
        return redirect(_voltar_para_fatura(compra))
    return render(request, "faturas/compra_excluir.html", {"compra": compra})


@login_required
@require_http_methods(["GET", "POST"])
def estornar(request, pk):
    compra = _compra(request, pk)
    hoje = hoje_do_usuario(request.user)
    disponivel = compra.valor_total_centavos - total_estornado(compra)
    inicial = {"valor": formatar_brl(disponivel).replace("R$ ", "")} if request.method == "GET" else None
    form = EstornoForm(request.POST or None, hoje=hoje, initial=inicial)
    if request.method == "POST" and form.is_valid():
        try:
            estorno = registrar_estorno(
                request.user, compra, valor_centavos=form.cleaned_data["valor"], confirmado_em=form.cleaned_data["data"],
            )
        except ValidationError as erro:
            _copiar_erros(form, erro)
        else:
            if estorno.pendente:
                messages.success(request, f"Estorno de {formatar_brl(estorno.valor_centavos)} anotado como pendente. Confirme quando aparecer na fatura.")
            else:
                messages.success(request, f"Estorno de {formatar_brl(estorno.valor_centavos)} abatido na fatura {estorno.fatura.vencimento:%m/%Y}.")
            return redirect("faturas:compra", pk=compra.pk)
    return render(request, "faturas/compra_estornar.html", {"compra": compra, "form": form, "disponivel": disponivel})


def _estorno(request, pk) -> Estorno:
    return get_object_or_404(Estorno.objects.do_usuario(request.user).select_related("cartao", "compra"), pk=pk)


def _destino(request, estorno: Estorno) -> str:
    """Volta para a página de onde veio, se for do próprio site; senão, para a compra."""
    voltar = request.POST.get("voltar", "")
    if voltar.startswith("/") and not voltar.startswith("//"):
        return voltar
    return reverse("faturas:compra", args=[estorno.compra_id]) if estorno.compra_id else reverse("faturas:painel")


@login_required
@require_POST
def estorno_confirmar(request, pk):
    estorno = _estorno(request, pk)
    estorno = confirmar_estorno(request.user, estorno, hoje_do_usuario(request.user))
    messages.success(request, f"Estorno confirmado: {formatar_brl(estorno.valor_centavos)} abatidos na fatura {estorno.fatura.vencimento:%m/%Y}.")
    return redirect(_destino(request, estorno))


@login_required
@require_POST
def estorno_excluir(request, pk):
    estorno = _estorno(request, pk)
    destino = _destino(request, estorno)
    excluir_estorno(request.user, estorno)
    messages.success(request, "Estorno removido.")
    return redirect(destino)
