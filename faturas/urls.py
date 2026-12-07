from django.urls import path

from . import views

app_name = "faturas"

urlpatterns = [
    path("", views.painel, name="painel"),
    path("registrar/", views.registrar, name="registrar"),
    path("cartoes/", views.cartoes, name="cartoes"),
    path("cartoes/novo/", views.novo_cartao, name="novo_cartao"),
    path("cartoes/<int:pk>/editar/", views.editar_cartao, name="editar_cartao"),
    path("cartoes/<int:pk>/simular-datas/", views.simular_datas, name="simular_datas"),
    path("cartoes/<int:pk>/padrao/", views.tornar_padrao, name="tornar_padrao"),
]
