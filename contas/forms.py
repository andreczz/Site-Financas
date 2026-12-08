"""Formulários de conta do allauth com os rótulos no padrão do site (sem ':' no final)."""

from allauth.account import forms as af
from allauth.mfa.base import forms as mfa_base
from allauth.mfa.totp import forms as mfa_totp
from django import forms


REQUISITOS_SENHA = (
    "Pelo menos 10 caracteres e um símbolo, como ! @ # $ %. "
    "Não pode ter só números nem ser parecida com o seu e-mail."
)


class _SemDoisPontos:
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("label_suffix", "")
        super().__init__(*args, **kwargs)
        # Uma frase só (a lista com marcas, ao vivo, vem do static/js/senha.js).
        if "password1" in self.fields:
            self.fields["password1"].help_text = REQUISITOS_SENHA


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


class ExcluirContaForm(_SemDoisPontos, forms.Form):
    """Confirmação em dois passos: a palavra EXCLUIR e, quando a conta tem senha, a senha."""

    senha = forms.CharField(
        label="Senha", required=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )
    confirmacao = forms.CharField(
        label="Para confirmar, digite EXCLUIR",
        widget=forms.TextInput(attrs={"autocomplete": "off", "autocapitalize": "characters"}),
    )

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.usuario = usuario
        self.pede_senha = usuario.has_usable_password()
        if self.pede_senha:
            self.fields["senha"].required = True
        else:
            del self.fields["senha"]

    def clean_confirmacao(self):
        valor = self.cleaned_data["confirmacao"].strip()
        if valor.upper() != "EXCLUIR":
            raise forms.ValidationError("Digite a palavra EXCLUIR para confirmar.")
        return valor

    def clean_senha(self):
        senha = self.cleaned_data["senha"]
        if not self.usuario.check_password(senha):
            raise forms.ValidationError("Senha incorreta.")
        return senha


class ConfirmarCodigoForm(_SemDoisPontos, af.ConfirmEmailVerificationCodeForm):
    pass


class ReautenticarForm(_SemDoisPontos, af.ReauthenticateForm):
    pass


class AtivarAutenticadorForm(_SemDoisPontos, mfa_totp.ActivateTOTPForm):
    pass


class CodigoDoisFatoresForm(_SemDoisPontos, mfa_base.AuthenticateForm):
    pass


class ReautenticarDoisFatoresForm(_SemDoisPontos, mfa_base.ReauthenticateForm):
    pass
