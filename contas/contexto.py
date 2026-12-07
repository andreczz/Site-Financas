from allauth.mfa.models import Authenticator


def seguranca(request):
    """Disponibiliza `sem_dois_fatores` em todas as páginas, para o aviso de proteção."""
    usuario = getattr(request, "user", None)
    if not usuario or not usuario.is_authenticated:
        return {}
    tem = Authenticator.objects.filter(
        user=usuario, type__in=[Authenticator.Type.TOTP, Authenticator.Type.WEBAUTHN]
    ).exists()
    return {"sem_dois_fatores": not tem}
