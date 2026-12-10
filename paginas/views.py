import logging
import os
from datetime import date
from zoneinfo import ZoneInfo

from allauth.mfa.models import Authenticator

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone

from contas.exclusao import excluir_conta
from contas.forms import ExcluirContaForm
from faturas.forms import RegistrarForm
from faturas.resumo import resumo_inicio
from faturas.servicos import hoje_do_usuario
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_safe

import json

from .gadgets import montar_gadgets, validar_layout

logger = logging.getLogger(__name__)


POLITICA_ATUALIZADA_EM = date(2026, 12, 7)


@require_safe
def inicio(request):
    if not request.user.is_authenticated:
        return render(request, "paginas/inicio.html")
    usuario = request.user
    hoje = hoje_do_usuario(usuario)
    resumo = resumo_inicio(usuario, hoje)
    contexto = {
        "resumo": resumo, "saudacao": _saudacao(usuario),
    }
    contexto["gadgets"], contexto["galeria"] = montar_gadgets(resumo, usuario.layout_inicio)
    contexto["galeria_vazia"] = all(grupo.todos_na_tela for grupo in contexto["galeria"])
    if resumo.faturas:
        padrao = next((f.cartao for f in resumo.faturas if f.cartao.padrao), resumo.faturas[0].cartao)
        contexto["form"] = RegistrarForm(usuario=usuario, initial={"cartao": padrao})
    return render(request, "paginas/inicio_logado.html", contexto)


@login_required
@require_POST
def salvar_layout_inicio(request):
    """Recebe a ordem dos gadgets do modo Editar. "restaurar" volta ao padrão."""
    if request.POST.get("restaurar"):
        request.user.layout_inicio = []
        request.user.save(update_fields=["layout_inicio"])
        return JsonResponse({"ok": True})
    try:
        dados = json.loads(request.POST.get("layout", ""))
        resumo = resumo_inicio(request.user, hoje_do_usuario(request.user))
        layout = validar_layout(dados, resumo)
    except (ValueError, TypeError):
        return JsonResponse({"erro": "Não deu para salvar. Recarregue a página e tente de novo."}, status=400)
    request.user.layout_inicio = layout
    request.user.save(update_fields=["layout_inicio"])
    return JsonResponse({"ok": True})


def _saudacao(usuario) -> str:
    hora = timezone.now().astimezone(ZoneInfo(usuario.fuso_horario)).hour
    return "Bom dia" if 5 <= hora < 12 else "Boa tarde" if 12 <= hora < 18 else "Boa noite"


@login_required
@require_safe
def conta(request):
    return render(request, "paginas/conta.html")


@login_required
def excluir_conta_view(request):
    form = ExcluirContaForm(request.POST or None, usuario=request.user)
    if request.method == "POST" and form.is_valid():
        excluir_conta(request.user)
        logout(request)  # a sessão não aponta mais para ninguém
        messages.success(request, "Sua conta e todos os seus dados foram excluídos.")
        return redirect("inicio")
    return render(request, "paginas/excluir_conta.html", {"form": form})


@login_required
@require_safe
def seguranca(request):
    """Resumo das proteções da conta: dois fatores (app) e chaves de acesso."""
    tipos = Authenticator.Type
    meus = Authenticator.objects.filter(user=request.user)
    return render(request, "paginas/seguranca.html", {
        "totp_ativo": meus.filter(type=tipos.TOTP).exists(),
        "tem_codigos": meus.filter(type=tipos.RECOVERY_CODES).exists(),
        "chaves": meus.filter(type=tipos.WEBAUTHN).count(),
    })


@require_safe
def privacidade(request):
    return render(request, "paginas/privacidade.html", {
        "contato": settings.CONTATO_PRIVACIDADE,
        "atualizada_em": POLITICA_ATUALIZADA_EM,
    })


@never_cache
@require_safe
def saude(request):
    """Usado pela hospedagem para saber se o site e o banco estão no ar.
    Não expõe detalhes técnicos: só 'ok' ou 'indisponivel'."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        logger.exception("Falha ao consultar o banco no teste de saúde")
        return JsonResponse({"status": "indisponivel"}, status=503)
    # Versão do código no ar (o Render informa o commit). Ajuda a conferir se uma publicação entrou.
    versao = os.environ.get("RENDER_GIT_COMMIT", "")[:7] or "local"
    return JsonResponse({"status": "ok", "versao": versao})
