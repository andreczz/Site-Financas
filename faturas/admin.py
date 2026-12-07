"""Painel administrativo: só leitura para faturas e compras, para suporte.
Alterações de dados financeiros devem passar pelo site, que registra o histórico."""

from django.contrib import admin

from .models import Cartao, Compra, Fatura, Parcela


class SomenteLeitura(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Cartao)
class CartaoAdmin(SomenteLeitura):
    list_display = ("apelido", "instituicao", "usuario", "dia_fechamento", "dia_vencimento", "padrao")
    search_fields = ("apelido", "usuario__email")


@admin.register(Fatura)
class FaturaAdmin(SomenteLeitura):
    list_display = ("cartao", "fechamento", "vencimento", "saldo_inicial_centavos")


class ParcelaInline(admin.TabularInline):
    model = Parcela
    extra = 0
    can_delete = False
    readonly_fields = ("numero", "valor_centavos", "fatura")


@admin.register(Compra)
class CompraAdmin(SomenteLeitura):
    list_display = ("descricao", "cartao", "data_compra", "valor_total_centavos", "quantidade_parcelas", "categoria")
    list_filter = ("categoria",)
    inlines = [ParcelaInline]
