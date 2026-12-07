"""Formulários das telas. Toda validação acontece no servidor."""

from zoneinfo import available_timezones

from django import forms

from nucleo.dinheiro import ValorInvalido, texto_para_centavos

from .models import Cartao
from .servicos import TAMANHO_MAXIMO_TEXTO


class CampoDinheiro(forms.CharField):
    """Aceita '1.234,56', '1234.56', 'R$ 50'. Devolve centavos (int) ou None."""

    TAMANHO_MAXIMO = 20

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("required", False)
        super().__init__(*args, **kwargs)
        self.widget.attrs.update({
            "inputmode": "decimal", "autocomplete": "off", "placeholder": "0,00",
            "maxlength": str(self.TAMANHO_MAXIMO),
        })

    def to_python(self, value):
        texto = super().to_python(value)
        if not texto:
            return None
        if len(texto) > self.TAMANHO_MAXIMO:
            raise forms.ValidationError("Valor longo demais.")
        try:
            return texto_para_centavos(texto)
        except ValorInvalido as erro:
            raise forms.ValidationError(str(erro)) from None


class RegistrarForm(forms.Form):
    texto = forms.CharField(
        max_length=TAMANHO_MAXIMO_TEXTO,
        widget=forms.Textarea(attrs={
            "rows": 2,
            "placeholder": "uber 27,90",
            "autocomplete": "off",
            "autocapitalize": "none",
            "spellcheck": "false",
            "enterkeyhint": "send",
        }),
    )
    cartao = forms.ModelChoiceField(queryset=Cartao.objects.none(), empty_label=None)
    fuso = forms.CharField(required=False, max_length=64, widget=forms.HiddenInput)
    confirmar = forms.BooleanField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        # Só os cartões da própria pessoa são opções válidas: outro id é recusado.
        self.fields["cartao"].queryset = Cartao.objects.do_usuario(usuario)
        self.fields["cartao"].label_from_instance = lambda c: f"@{c.apelido}"

    def clean_fuso(self):
        fuso = self.cleaned_data["fuso"]
        return fuso if fuso in available_timezones() else ""


class SemDoisPontos:
    """Rótulos sem ':' no final, como no resto do site."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("label_suffix", "")
        super().__init__(*args, **kwargs)


class NovoCartaoForm(SemDoisPontos, forms.Form):
    apelido = forms.CharField(
        max_length=30,
        help_text="Curto, para digitar depois do @. Ex.: xp, nubank.",
        widget=forms.TextInput(attrs={"autocapitalize": "none", "autocomplete": "off"}),
    )
    instituicao = forms.CharField(label="Banco", max_length=60)
    dia_fechamento = forms.IntegerField(
        label="Dia do fechamento", min_value=1, max_value=31,
        widget=forms.NumberInput(attrs={"inputmode": "numeric"}),
    )
    dia_vencimento = forms.IntegerField(
        label="Dia do vencimento", min_value=1, max_value=31,
        widget=forms.NumberInput(attrs={"inputmode": "numeric"}),
    )
    compras_no_dia_do_fechamento = forms.ChoiceField(
        label="Compras feitas no dia do fechamento",
        choices=Cartao.NoDiaDoFechamento.choices,
        initial=Cartao.NoDiaDoFechamento.SEGUINTE,
        widget=forms.RadioSelect,
    )
    meta = CampoDinheiro(label="Meta de gastos por fatura (opcional)")
    limite = CampoDinheiro(label="Limite do banco (opcional)")
    saldo_inicial = CampoDinheiro(
        label="Valor atual da fatura (opcional)",
        help_text="O que a fatura já tem hoje, antes de você começar a registrar aqui.",
    )


class EditarCartaoForm(SemDoisPontos, forms.ModelForm):
    meta = CampoDinheiro(label="Meta de gastos por fatura (opcional)")
    limite = CampoDinheiro(label="Limite do banco (opcional)")

    class Meta:
        model = Cartao
        fields = ["instituicao"]
        labels = {"instituicao": "Banco"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo, valor in (("meta", self.instance.meta_centavos), ("limite", self.instance.limite_centavos)):
            if valor:
                self.initial[campo] = f"{valor // 100},{valor % 100:02d}"

    def save(self, commit=True):
        self.instance.meta_centavos = self.cleaned_data["meta"]
        self.instance.limite_centavos = self.cleaned_data["limite"]
        return super().save(commit)
