"""Importar a fatura em PDF do banco: enviar o arquivo, conferir e confirmar."""

from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods

from nucleo.fatura_pdf import ErroLeitura, ler_fatura

from .forms import ImportarFaturaForm
from .importacao import aplicar, planejar
from .models import Cartao

CHAVE = "importacao_fatura"  # o plano (só dados lidos, sem arquivo nem senha) entre ler e confirmar


@sensitive_post_parameters("senha")
@login_required
@require_http_methods(["GET", "POST"])
def importar(request):
    cartoes = list(Cartao.objects.do_usuario(request.user))
    if not cartoes:
        return redirect("faturas:novo_cartao")
    pedido = request.GET.get("cartao")
    inicial = next((c for c in cartoes if c.apelido == pedido), cartoes[0])
    form = ImportarFaturaForm(request.POST or None, request.FILES or None, usuario=request.user,
                              initial={"cartao": inicial})
    if request.method == "POST" and form.is_valid():
        try:
            lida = ler_fatura(form.cleaned_data["arquivo"].read(), form.cleaned_data["senha"])
            plano = planejar(request.user, form.cleaned_data["cartao"], lida)
        except ErroLeitura as erro:
            form.add_error(None, str(erro))
        else:
            request.session[CHAVE] = plano
            return redirect("faturas:importar_conferir")
    return render(request, "faturas/importar.html", {"form": form})


@login_required
@require_http_methods(["GET", "POST"])
def conferir(request):
    plano = request.session.get(CHAVE)
    cartao = plano and Cartao.objects.filter(pk=plano["cartao"], usuario=request.user).first()
    if not cartao:
        return redirect("faturas:importar")
    vencimento = date.fromisoformat(plano["vencimento"])
    if request.method == "POST":
        if "cancelar" in request.POST:
            request.session.pop(CHAVE, None)
            return redirect(f"{reverse('faturas:painel')}?cartao={cartao.apelido}")
        escolhidos = {int(x) for x in request.POST.getlist("itens") if x.isdigit()}
        try:
            n = aplicar(request.user, plano, escolhidos)
        except ValidationError as erro:
            messages.error(request, " ".join(erro.messages))
            return redirect("faturas:importar")
        request.session.pop(CHAVE, None)
        if n:
            messages.success(request, f"{n} compra{'s' if n > 1 else ''} importada{'s' if n > 1 else ''} da fatura.")
        else:
            messages.info(request, "Nenhuma compra foi importada.")
        return redirect(f"{reverse('faturas:painel')}?cartao={cartao.apelido}&ref={vencimento:%Y-%m}")

    itens = [dict(it, data=date.fromisoformat(it["data"])) for it in plano["itens"]]
    soma = sum(it["valor"] for it in itens)
    creditos = sum(c["valor"] for c in plano["creditos"])
    total = plano["total_devido"]
    return render(request, "faturas/importar_conferir.html", {
        "cartao": cartao,
        "vencimento": vencimento,
        "itens": itens,
        "novas": sum(1 for it in itens if it["situacao"] == "nova"),
        "registradas": sum(1 for it in itens if it["situacao"] == "registrada"),
        "soma": soma,
        "creditos": plano["creditos"],
        "total_devido": total,
        # Compras + créditos devem dar o total devido; se não der, algo não foi lido.
        "confere": total is None or soma + creditos == total or soma == total,
        "saldo_inicial": plano["saldo_inicial"],
    })
