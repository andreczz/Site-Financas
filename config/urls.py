from django.contrib import admin
from django.urls import path

from paginas import views

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("saude/", views.saude, name="saude"),
    # Endereço do painel administrativo não óbvio, para reduzir tentativas automáticas.
    path("gestao-interna/", admin.site.urls),
]
