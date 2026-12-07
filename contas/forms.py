"""Formulários de conta do allauth com os rótulos no padrão do site (sem ':' no final)."""

from allauth.account import forms as af


class _SemDoisPontos:
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("label_suffix", "")
        super().__init__(*args, **kwargs)


class EntrarForm(_SemDoisPontos, af.LoginForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "login" in self.fields:
            self.fields["login"].label = "E-mail"
        if "remember" in self.fields:
            self.fields["remember"].label = "Manter conectado neste aparelho"


class CadastroForm(_SemDoisPontos, af.SignupForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "email" in self.fields:
            self.fields["email"].label = "E-mail"


class TrocarSenhaForm(_SemDoisPontos, af.ChangePasswordForm):
    pass


class RedefinirSenhaForm(_SemDoisPontos, af.ResetPasswordForm):
    pass


class NovaSenhaForm(_SemDoisPontos, af.ResetPasswordKeyForm):
    pass


class AdicionarEmailForm(_SemDoisPontos, af.AddEmailForm):
    pass
