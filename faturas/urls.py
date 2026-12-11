from django.urls import path

from . import views, views_compras, views_importacao

app_name = "faturas"

urlpatterns = [
    path("", views.painel, name="painel"),
    path("registrar/", views.registrar, name="registrar"),
    path("cartoes/", views.cartoes, name="cartoes"),
    path("cartoes/novo/", views.novo_cartao, name="novo_cartao"),
    path("cartoes/parcelas-em-andamento/", views.parcelas_em_andamento, name="parcelas_em_andamento"),
    path("importar/", views_importacao.importar, name="importar"),
    path("importar/conferir/", views_importacao.conferir, name="importar_conferir"),
    path("cartoes/<int:pk>/editar/", views.editar_cartao, name="editar_cartao"),
    path("cartoes/<int:pk>/simular-datas/", views.simular_datas, name="simular_datas"),
    path("cartoes/<int:pk>/padrao/", views.tornar_padrao, name="tornar_padrao"),
    path("cartoes/<int:pk>/excluir/", views.excluir_cartao_view, name="excluir_cartao"),
    path("compras/<int:pk>/", views_compras.detalhe, name="compra"),
    path("compras/<int:pk>/corrigir/", views_compras.corrigir, name="compra_corrigir"),
    path("compras/<int:pk>/excluir/", views_compras.excluir, name="compra_excluir"),
    path("compras/<int:pk>/estornar/", views_compras.estornar, name="compra_estornar"),
    path("estornos/<int:pk>/confirmar/", views_compras.estorno_confirmar, name="estorno_confirmar"),
    path("estornos/<int:pk>/excluir/", views_compras.estorno_excluir, name="estorno_excluir"),
]
