"""Cartões, faturas, compras e parcelas.

Regras de modelagem:
- Valores sempre em centavos (inteiros), nunca negativos aqui.
- Toda consulta passa pelo dono: use os métodos `do_usuario(...)`.
  Nunca busque um cartão ou compra só pelo id vindo da tela.
"""

import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q, Sum

from nucleo.categorias import normalizar
from nucleo.ciclos import MAX_DIAS_ANTES, Ciclo, ConfigCartao, Linha, RegraAntiga

from .bancos import ESCOLHAS_BANCO, ESCOLHAS_COR, TEXTURAS, classes_visuais

MAX_CARTOES_POR_USUARIO = 20
LIMITE_VALOR_CENTAVOS = 100_000_000_00  # R$ 100 milhões: só uma trava contra digitação absurda


def normalizar_apelido(texto: str) -> str:
    """'Nubank Roxo' -> 'nubank-roxo'. É o que se digita depois do @."""
    return re.sub(r"[^a-z0-9]+", "-", normalizar(texto)).strip("-")[:30]


def validar_apelido(valor: str) -> None:
    if not valor or valor != normalizar_apelido(valor):
        raise ValidationError("Use só letras, números e hífen (ex.: nubank, xp-black).")


class DoUsuarioQuerySet(models.QuerySet):
    campo_dono = "usuario"

    def do_usuario(self, usuario):
        return self.filter(**{self.campo_dono: usuario})


class CartaoQuerySet(DoUsuarioQuerySet):
    campo_dono = "usuario"


class Cartao(models.Model):
    class NoDiaDoFechamento(models.TextChoices):
        SEGUINTE = "seguinte", "Entram na fatura seguinte"
        ATUAL = "atual", "Entram na fatura que está fechando"

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="cartoes")
    apelido = models.CharField(max_length=30, validators=[validar_apelido])
    instituicao = models.CharField("banco ou instituição", max_length=60)
    banco = models.CharField(max_length=20, choices=ESCOLHAS_BANCO, default="outro")
    cor = models.CharField("cor do cartão", max_length=20, choices=ESCOLHAS_COR, blank=True, default="")
    textura = models.CharField(max_length=10, choices=TEXTURAS, default="lisa")
    # Fechamento por dia fixo (dia_fechamento) OU um número de dias antes do vencimento.
    dia_fechamento = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(31)]
    )
    dias_antes_vencimento = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(MAX_DIAS_ANTES)]
    )
    dia_vencimento = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(31)])
    compras_no_dia_do_fechamento = models.CharField(
        max_length=10, choices=NoDiaDoFechamento.choices, default=NoDiaDoFechamento.SEGUINTE
    )
    limite_centavos = models.BigIntegerField(
        "limite do banco", null=True, blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(LIMITE_VALOR_CENTAVOS)],
    )
    meta_centavos = models.BigIntegerField(
        "meta de gastos por fatura", null=True, blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(LIMITE_VALOR_CENTAVOS)],
    )
    padrao = models.BooleanField("cartão padrão", default=False)
    criado_em = models.DateTimeField(auto_now_add=True)

    objects = CartaoQuerySet.as_manager()

    class Meta:
        verbose_name = "cartão"
        verbose_name_plural = "cartões"
        ordering = ["-padrao", "apelido"]
        constraints = [
            models.UniqueConstraint(fields=["usuario", "apelido"], name="apelido_unico_por_usuario"),
            models.UniqueConstraint(
                fields=["usuario"], condition=Q(padrao=True), name="um_cartao_padrao_por_usuario"
            ),
            models.CheckConstraint(
                condition=Q(dia_fechamento__gte=1, dia_fechamento__lte=31)
                & Q(dia_vencimento__gte=1, dia_vencimento__lte=31),
                name="dias_do_cartao_validos",
            ),
            models.CheckConstraint(
                condition=(Q(dia_fechamento__isnull=False) & Q(dias_antes_vencimento__isnull=True))
                | (Q(dia_fechamento__isnull=True) & Q(dias_antes_vencimento__gte=1)
                   & Q(dias_antes_vencimento__lte=MAX_DIAS_ANTES)),
                name="um_jeito_de_fechar",
            ),
        ]

    def __str__(self) -> str:
        return f"@{self.apelido}"

    @property
    def config(self) -> ConfigCartao:
        """Regra atual de datas (sem as regras antigas)."""
        return ConfigCartao(
            dia_fechamento=self.dia_fechamento,
            dia_vencimento=self.dia_vencimento,
            fechamento_vai_para_seguinte=(
                self.compras_no_dia_do_fechamento == self.NoDiaDoFechamento.SEGUINTE
            ),
            dias_antes_vencimento=self.dias_antes_vencimento,
        )

    @property
    def linha(self) -> Linha:
        """Todos os ciclos do cartão, inclusive os de datas antigas. Use para enquadrar compras."""
        antigas = [r.regra for r in self.regras_antigas.all()]
        return Linha(self.config, antigas)

    @property
    def classes_visuais(self) -> str:
        return classes_visuais(self.banco, self.cor, self.textura)


class RegraAnterior(models.Model):
    """Datas que o cartão usava antes de uma troca. Valeram até a fatura `ultimo_vencimento`."""

    cartao = models.ForeignKey(Cartao, on_delete=models.CASCADE, related_name="regras_antigas")
    dia_fechamento = models.PositiveSmallIntegerField(null=True)
    dias_antes_vencimento = models.PositiveSmallIntegerField(null=True)
    dia_vencimento = models.PositiveSmallIntegerField()
    compras_no_dia_do_fechamento = models.CharField(max_length=10)
    ultimo_fechamento = models.DateField()
    ultimo_vencimento = models.DateField()
    trocada_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["ultimo_vencimento"]
        constraints = [
            models.UniqueConstraint(fields=["cartao", "ultimo_vencimento"], name="uma_regra_por_fatura_final"),
        ]

    @property
    def regra(self) -> RegraAntiga:
        return RegraAntiga(
            ConfigCartao(
                dia_fechamento=self.dia_fechamento,
                dia_vencimento=self.dia_vencimento,
                fechamento_vai_para_seguinte=self.compras_no_dia_do_fechamento == "seguinte",
                dias_antes_vencimento=self.dias_antes_vencimento,
            ),
            Ciclo(self.ultimo_fechamento, self.ultimo_vencimento),
        )


class FaturaQuerySet(DoUsuarioQuerySet):
    campo_dono = "cartao__usuario"


class Fatura(models.Model):
    """Um ciclo do cartão, identificado pela data de vencimento."""

    cartao = models.ForeignKey(Cartao, on_delete=models.CASCADE, related_name="faturas")
    fechamento = models.DateField()
    vencimento = models.DateField()
    # Valor que a fatura já tinha quando o acompanhamento começou (sem detalhamento).
    saldo_inicial_centavos = models.BigIntegerField(
        default=0, validators=[MinValueValidator(0), MaxValueValidator(LIMITE_VALOR_CENTAVOS)]
    )
    saldo_inicial_referencia = models.DateField("data de referência do saldo inicial", null=True, blank=True)

    objects = FaturaQuerySet.as_manager()

    class Meta:
        ordering = ["cartao", "vencimento"]
        constraints = [
            # Conferida só no fim da transação: a troca de datas remaneja várias faturas de uma vez.
            models.UniqueConstraint(
                fields=["cartao", "vencimento"], name="uma_fatura_por_vencimento",
                deferrable=models.Deferrable.DEFERRED,
            ),
            models.CheckConstraint(condition=Q(saldo_inicial_centavos__gte=0), name="saldo_inicial_nao_negativo"),
        ]

    def __str__(self) -> str:
        return f"{self.cartao} — {self.vencimento:%m/%Y}"

    def total_compras_centavos(self) -> int:
        return self.parcelas.aggregate(total=Sum("valor_centavos"))["total"] or 0

    def total_estornos_centavos(self) -> int:
        return self.estornos.aggregate(total=Sum("valor_centavos"))["total"] or 0

    def total_bruto_centavos(self) -> int:
        """Saldo inicial + parcelas − estornos confirmados nesta fatura. Pode dar negativo."""
        return self.saldo_inicial_centavos + self.total_compras_centavos() - self.total_estornos_centavos()

    def total_centavos(self) -> int:
        """O que a pessoa paga: nunca negativo, já com o crédito de faturas anteriores."""
        from .saldos import saldo_da_fatura

        return saldo_da_fatura(self.cartao, self.vencimento).total


class CompraQuerySet(DoUsuarioQuerySet):
    campo_dono = "cartao__usuario"


class Compra(models.Model):
    cartao = models.ForeignKey(Cartao, on_delete=models.PROTECT, related_name="compras")
    descricao = models.CharField(max_length=120)
    valor_total_centavos = models.BigIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(LIMITE_VALOR_CENTAVOS)]
    )
    quantidade_parcelas = models.PositiveSmallIntegerField(default=1)
    # Parcelas em andamento: compra feita antes de usar o app. Só existem as parcelas a partir
    # desta (as anteriores já foram pagas). Nesse caso, data_compra é o dia do cadastro.
    parcela_inicial = models.PositiveSmallIntegerField(default=1)
    # Veio da fatura em PDF do banco (a data é a da compra, mesmo nas parcelas em andamento).
    importada = models.BooleanField(default=False)
    data_compra = models.DateField()
    categoria = models.CharField(max_length=60)
    subcategoria = models.CharField(max_length=60, blank=True)
    # Compra feita no dia do fechamento: a fatura indicada é uma previsão.
    duvida_fechamento = models.BooleanField(default=False)
    registrado_em = models.DateTimeField(auto_now_add=True)
    # Excluída: some das faturas (as parcelas são apagadas), mas fica no histórico.
    cancelada_em = models.DateTimeField(null=True, blank=True)

    objects = CompraQuerySet.as_manager()

    class Meta:
        ordering = ["-data_compra", "-registrado_em"]
        constraints = [
            models.CheckConstraint(condition=Q(valor_total_centavos__gt=0), name="compra_valor_positivo"),
            models.CheckConstraint(
                condition=Q(quantidade_parcelas__gte=1, quantidade_parcelas__lte=48),
                name="compra_parcelas_validas",
            ),
            models.CheckConstraint(
                condition=Q(parcela_inicial__gte=1, parcela_inicial__lte=models.F("quantidade_parcelas")),
                name="compra_parcela_inicial_valida",
            ),
        ]
        indexes = [models.Index(fields=["cartao", "data_compra"])]

    def __str__(self) -> str:
        return f"{self.descricao} ({self.data_compra:%d/%m/%Y})"

    @property
    def parcelada(self) -> bool:
        return self.quantidade_parcelas > 1

    @property
    def em_andamento(self) -> bool:
        """Cadastrada como parcelas em andamento (começou antes de usar o app)."""
        return self.parcela_inicial > 1

    @property
    def valor_parcela_centavos(self) -> int:
        return self.valor_total_centavos // self.quantidade_parcelas


class Parcela(models.Model):
    compra = models.ForeignKey(Compra, on_delete=models.CASCADE, related_name="parcelas")
    fatura = models.ForeignKey(Fatura, on_delete=models.PROTECT, related_name="parcelas")
    numero = models.PositiveSmallIntegerField()
    valor_centavos = models.BigIntegerField()
    # Parcelas em andamento: quanto desta parcela já estava no valor inicial da fatura e foi
    # separado dele. Volta para o valor inicial se a parcela for apagada.
    separado_do_saldo_centavos = models.BigIntegerField(default=0)

    class Meta:
        ordering = ["compra", "numero"]
        constraints = [
            models.UniqueConstraint(fields=["compra", "numero"], name="parcela_unica_por_numero"),
            models.CheckConstraint(condition=Q(valor_centavos__gt=0), name="parcela_valor_positivo"),
        ]

    def __str__(self) -> str:
        return f"{self.compra.descricao} {self.numero}/{self.compra.quantidade_parcelas}"


class EstornoQuerySet(DoUsuarioQuerySet):
    campo_dono = "cartao__usuario"


class Estorno(models.Model):
    """Dinheiro que volta para o cartão. É um registro à parte: a compra original não muda.

    Pendente: a loja prometeu, mas ainda não apareceu na fatura (não abate o total).
    Confirmado: apareceu na fatura `fatura` e abate o total dela.
    """

    cartao = models.ForeignKey(Cartao, on_delete=models.PROTECT, related_name="estornos")
    compra = models.ForeignKey(Compra, on_delete=models.PROTECT, null=True, blank=True, related_name="estornos")
    fatura = models.ForeignKey(Fatura, on_delete=models.PROTECT, null=True, blank=True, related_name="estornos")
    descricao = models.CharField(max_length=120)
    valor_centavos = models.BigIntegerField(validators=[MinValueValidator(1), MaxValueValidator(LIMITE_VALOR_CENTAVOS)])
    registrado_em = models.DateTimeField(auto_now_add=True)
    confirmado_em = models.DateField(null=True, blank=True)

    objects = EstornoQuerySet.as_manager()

    class Meta:
        ordering = ["-registrado_em"]
        constraints = [
            models.CheckConstraint(condition=Q(valor_centavos__gt=0), name="estorno_valor_positivo"),
            models.CheckConstraint(
                condition=Q(fatura__isnull=True, confirmado_em__isnull=True)
                | Q(fatura__isnull=False, confirmado_em__isnull=False),
                name="estorno_confirmado_tem_fatura",
            ),
        ]

    def __str__(self) -> str:
        return f"Estorno {self.descricao}"

    @property
    def pendente(self) -> bool:
        return self.fatura_id is None


class HistoricoCompra(models.Model):
    """O que mudou numa compra: correções, exclusão e estornos. Só leitura para a pessoa."""

    compra = models.ForeignKey(Compra, on_delete=models.CASCADE, related_name="historico")
    quando = models.DateTimeField(auto_now_add=True)
    acao = models.CharField(max_length=20)
    detalhes = models.JSONField(default=list)  # lista de frases ("Valor: R$ 50,00 → R$ 45,00")

    class Meta:
        ordering = ["-quando", "-pk"]
