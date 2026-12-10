from django.contrib import admin
from django.contrib.auth.decorators import login_required
from django.urls import include, path

from contas.codigos import ver_codigos

from paginas import views

# O painel administrativo usa o mesmo login do site (com dois fatores),
# em vez da tela de login própria do Django, que não pede o segundo fator.
admin.site.login = login_required(admin.site.login)

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("saude/", views.saude, name="saude"),
    path("inicio/layout/", views.salvar_layout_inicio, name="salvar_layout_inicio"),
    path("privacidade/", views.privacidade, name="privacidade"),
    path("conta/", views.conta, name="conta"),
    path("conta/seguranca/", views.seguranca, name="seguranca"),
    path("conta/excluir/", views.excluir_conta_view, name="excluir_conta"),
    path("fatura/", include("faturas.urls")),
    # Antes das rotas do allauth: os códigos de recuperação pedem a senha toda vez.
    path("contas/2fa/recovery-codes/", ver_codigos, name="ver_codigos_recuperacao"),
    path("contas/", include("allauth.urls")),
    # Endereço do painel administrativo não óbvio, para reduzir tentativas automáticas.
    path("gestao-interna/", admin.site.urls),
]
