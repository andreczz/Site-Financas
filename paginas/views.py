import logging

from allauth.mfa.models import Authenticator
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

logger = logging.getLogger(__name__)


@require_GET
def inicio(request):
    tem_dois_fatores = (
        request.user.is_authenticated
        and Authenticator.objects.filter(
            user=request.user, type__in=[Authenticator.Type.TOTP, Authenticator.Type.WEBAUTHN]
        ).exists()
    )
    return render(request, "paginas/inicio.html", {"tem_dois_fatores": tem_dois_fatores})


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
