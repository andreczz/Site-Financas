"""Códigos de recuperação: pede a senha toda vez antes de mostrar.

O allauth só pede de novo depois de 5 minutos. Aqui, cada visualização exige uma
confirmação de identidade nova (feita no máximo 2 minutos antes e ainda não usada).
"""

import time

from allauth.account.adapter import get_adapter
from allauth.account.internal.flows.login import get_authentication_records
from allauth.account.internal.flows.reauthentication import suspend_request
from allauth.mfa.recovery_codes.views import view_recovery_codes
from django.contrib.auth.decorators import login_required
from django.views.decorators.cache import never_cache

CHAVE_VISTO = "codigos_recuperacao_vistos_em"
VALIDADE = 120  # segundos entre confirmar a senha e abrir os códigos


def _ultima_confirmacao(request):
    registros = [r for r in get_authentication_records(request, request.user) if r.get("reauthenticated")]
    return registros[-1]["at"] if registros else None


@never_cache
@login_required
def ver_codigos(request):
    confirmado = _ultima_confirmacao(request)
    visto = request.session.get(CHAVE_VISTO)
    precisa_confirmar = (
        confirmado is None
        or time.time() - confirmado > VALIDADE
        or (visto is not None and visto >= confirmado)
    )
    if precisa_confirmar:
        metodos = get_adapter().get_reauthentication_methods(request.user)
        return suspend_request(request, metodos[0]["url"])
    request.session[CHAVE_VISTO] = time.time()
    return view_recovery_codes(request)
