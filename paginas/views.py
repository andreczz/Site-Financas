import logging

from allauth.mfa.models import Authenticator

from django.contrib.auth.decorators import login_required
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

logger = logging.getLogger(__name__)


@require_GET
def inicio(request):
    if request.user.is_authenticated:
        return redirect("faturas:painel")
    return render(request, "paginas/inicio.html")


@login_required
@require_GET
def conta(request):
    return render(request, "paginas/conta.html")


@login_required
@require_GET
def seguranca(request):
    """Resumo das proteções da conta: dois fatores (app) e chaves de acesso."""
    tipos = Authenticator.Type
    meus = Authenticator.objects.filter(user=request.user)
    return render(request, "paginas/seguranca.html", {
        "totp_ativo": meus.filter(type=tipos.TOTP).exists(),
        "tem_codigos": meus.filter(type=tipos.RECOVERY_CODES).exists(),
        "chaves": meus.filter(type=tipos.WEBAUTHN).count(),
    })


@never_cache
@require_GET
def saude(request):
    """Usado pela hospedagem para saber se o site e o banco estão no ar.
    Não expõe detalhes técnicos: só 'ok' ou 'indisponivel'."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        logger.exception("Falha ao consultar o banco no teste de saúde")
        return JsonResponse({"status": "indisponivel"}, status=503)
    return JsonResponse({"status": "ok"})
