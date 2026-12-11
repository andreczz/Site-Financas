"""Formulários das telas. Toda validação acontece no servidor."""

from zoneinfo import available_timezones

from django import forms

from nucleo.dinheiro import ValorInvalido, formatar_brl, texto_para_centavos

from nucleo.categorias import Categoria, categoria_por_texto, todas_as_categorias
from nucleo.ciclos import MAX_DIAS_ANTES
from nucleo.parcelas import PRIMEIRA_PARCELA

from .bancos import ESCOLHAS_BANCO, ESCOLHAS_COR, TEXTURAS, deduzir_banco, nome_do_banco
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
            "rows": 1,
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
    confirmar_antigas = forms.BooleanField(required=False, widget=forms.HiddenInput)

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


_ERROS_DIA = {
    "required": "Informe o dia.",
    "invalid": "Digite só números.",
    "min_value": "Selecione um dia entre 01 e 31.",
    "max_value": "Selecione um dia entre 01 e 31.",
}


def _attrs_dia(maximo, tipo="dia"):
    """Campo curto de números: no máximo 2 dígitos, teclado numérico no celular."""
    return {
        "inputmode": "numeric", "pattern": "[0-9]*", "maxlength": "2",
        "autocomplete": "off", "data-limite": str(maximo), "data-tipo-numero": tipo,
    }


class _CamposDoCartao(SemDoisPontos, forms.Form):
    """Campos comuns ao cadastro e à personalização do cartão."""

    TIPOS_FECHAMENTO = [("dia", "Num dia fixo do mês"), ("antes", "Alguns dias antes do vencimento")]

    apelido = forms.CharField(
        max_length=30,
        help_text="Curto, para digitar depois da compra. Ex.: uber 20 @xp",
        widget=forms.TextInput(attrs={"autocapitalize": "none", "autocomplete": "off", "spellcheck": "false"}),
    )
    banco = forms.ChoiceField(choices=[("", "Escolha o banco")] + ESCOLHAS_BANCO, required=False)
    instituicao = forms.CharField(
        label="Nome do banco", max_length=60, required=False,
        help_text="Só quando o banco não está na lista.",
    )
    tipo_fechamento = forms.ChoiceField(
        label="A fatura fecha", choices=TIPOS_FECHAMENTO, initial="dia", required=False,
        widget=forms.RadioSelect,
    )
    dia_fechamento = forms.IntegerField(
        label="Fechamento", min_value=1, max_value=31, required=False,
        widget=forms.TextInput(attrs=_attrs_dia(31)), error_messages=_ERROS_DIA,
    )
    dias_antes_vencimento = forms.IntegerField(
        label="Dias antes", min_value=1, max_value=MAX_DIAS_ANTES, required=False,
        widget=forms.TextInput(attrs=_attrs_dia(MAX_DIAS_ANTES, "dias")),
        error_messages={
            "invalid": "Digite só números.",
            "min_value": f"Use um número de 1 a {MAX_DIAS_ANTES}.",
            "max_value": f"Use um número de 1 a {MAX_DIAS_ANTES}.",
        },
    )
    dia_vencimento = forms.IntegerField(
        label="Vencimento", min_value=1, max_value=31,
        widget=forms.TextInput(attrs=_attrs_dia(31)), error_messages=_ERROS_DIA,
    )
    compras_no_dia_do_fechamento = forms.ChoiceField(
        label="Compras feitas no dia do fechamento",
        choices=Cartao.NoDiaDoFechamento.choices,
        initial=Cartao.NoDiaDoFechamento.SEGUINTE,
        widget=forms.RadioSelect,
    )
    meta = CampoDinheiro(label="Meta por fatura", help_text="Quanto você quer gastar. Os alertas usam a meta.")
    limite = CampoDinheiro(label="Limite do banco", help_text="O que o banco libera. Não é meta de gastos.")

    def clean(self):
        dados = super().clean()
        banco = dados.get("banco") or deduzir_banco(dados.get("instituicao", ""))
        dados["banco"] = banco
        if banco == "outro" and not (dados.get("instituicao") or "").strip():
            self.add_error("instituicao", "Escreva o nome do banco.")
        elif banco != "outro":
            dados["instituicao"] = nome_do_banco(banco)
        if dados.get("tipo_fechamento") == "antes":
            if not dados.get("dias_antes_vencimento") and "dias_antes_vencimento" not in self.errors:
                self.add_error("dias_antes_vencimento", "Informe quantos dias antes do vencimento a fatura fecha.")
            dados["dia_fechamento"] = None
        else:
            dados["tipo_fechamento"] = "dia"
            if not dados.get("dia_fechamento") and "dia_fechamento" not in self.errors:
                self.add_error("dia_fechamento", "Informe o dia do fechamento.")
            dados["dias_antes_vencimento"] = None
        return dados

    def dados_do_cartao(self) -> dict:
        d = self.cleaned_data
        return {
            "apelido": d["apelido"],
            "banco": d["banco"],
            "instituicao": d.get("instituicao", ""),
            "dia_fechamento": d["dia_fechamento"],
            "dias_antes_vencimento": d["dias_antes_vencimento"],
            "dia_vencimento": d["dia_vencimento"],
            "compras_no_dia_do_fechamento": d["compras_no_dia_do_fechamento"],
            "meta_centavos": d["meta"],
            "limite_centavos": d["limite"],
        }


class NovoCartaoForm(_CamposDoCartao):
    saldo_inicial = CampoDinheiro(
        label="Valor atual da fatura",
        help_text="O total que a fatura já tem hoje, como aparece no banco.",
    )


class PersonalizarCartaoForm(_CamposDoCartao):
    cor = forms.ChoiceField(choices=ESCOLHAS_COR, required=False, widget=forms.RadioSelect)
    textura = forms.ChoiceField(choices=TEXTURAS, widget=forms.RadioSelect)

    def __init__(self, *args, cartao, **kwargs):
        kwargs.setdefault("initial", {
            "apelido": cartao.apelido,
            "banco": cartao.banco,
            "instituicao": "" if cartao.instituicao == nome_do_banco(cartao.banco) else cartao.instituicao,
            "cor": cartao.cor,
            "textura": cartao.textura,
            "tipo_fechamento": "antes" if cartao.dias_antes_vencimento else "dia",
            "dia_fechamento": cartao.dia_fechamento,
            "dias_antes_vencimento": cartao.dias_antes_vencimento,
            "dia_vencimento": cartao.dia_vencimento,
            "compras_no_dia_do_fechamento": cartao.compras_no_dia_do_fechamento,
            "meta": _como_texto(cartao.meta_centavos),
            "limite": _como_texto(cartao.limite_centavos),
        })
        super().__init__(*args, **kwargs)
        self.fields["apelido"].help_text = "Compras antigas continuam no cartão. Só muda o que você digita depois do @."

    def dados_do_cartao(self) -> dict:
        dados = super().dados_do_cartao()
        dados["cor"] = self.cleaned_data["cor"]
        dados["textura"] = self.cleaned_data["textura"]
        return dados


def _como_texto(centavos):
    """1500,00 -> '1.500,00' (como a pessoa digitaria)."""
    return formatar_brl(centavos).replace("R$ ", "") if centavos else ""


class CorrigirCompraForm(SemDoisPontos, forms.Form):
    descricao = forms.CharField(label="Descrição", max_length=120)
    valor = CampoDinheiro(label="Valor total", required=True)
    quantidade_parcelas = forms.IntegerField(
        label="Parcelas", min_value=1, max_value=48, widget=forms.NumberInput(attrs={"inputmode": "numeric"}),
    )
    data_compra = forms.DateField(label="Data da compra", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    cartao = forms.ModelChoiceField(label="Cartão", queryset=Cartao.objects.none(), empty_label=None)
    categoria = forms.ChoiceField(label="Categoria")

    def __init__(self, *args, usuario, compra, hoje, **kwargs):
        kwargs.setdefault("initial", {
            "descricao": compra.descricao,
            "valor": _como_texto(compra.valor_total_centavos),
            "quantidade_parcelas": compra.quantidade_parcelas,
            "data_compra": compra.data_compra,
            "cartao": compra.cartao,
            "categoria": str(Categoria(compra.categoria, compra.subcategoria or None)),
        })
        super().__init__(*args, **kwargs)
        self.hoje = hoje
        self.fields["cartao"].queryset = Cartao.objects.do_usuario(usuario)
        self.fields["cartao"].label_from_instance = lambda c: f"@{c.apelido}"
        self.fields["categoria"].choices = [(str(c), str(c)) for c in todas_as_categorias()]

    def clean_data_compra(self):
        data = self.cleaned_data["data_compra"]
        if data > self.hoje:
            raise forms.ValidationError("A data da compra não pode ser futura.")
        return data

    def clean_categoria(self):
        categoria = categoria_por_texto(self.cleaned_data["categoria"])
        if categoria is None:
            raise forms.ValidationError("Escolha uma categoria da lista.")
        return categoria


class EstornoForm(SemDoisPontos, forms.Form):
    SITUACOES = [
        ("pendente", "Ainda não apareceu na fatura"),
        ("apareceu", "Já apareceu na fatura"),
    ]
    valor = CampoDinheiro(label="Valor do estorno", required=True)
    situacao = forms.ChoiceField(label="Situação", choices=SITUACOES, initial="pendente", widget=forms.RadioSelect)
    data = forms.DateField(
        label="Data em que apareceu", required=False,
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        help_text="Use a data que aparece no extrato do banco. Se for depois do fechamento, o estorno abate a fatura seguinte.",
    )

    def __init__(self, *args, hoje, **kwargs):
        super().__init__(*args, **kwargs)
        self.hoje = hoje
        self.fields["data"].initial = hoje

    def clean(self):
        dados = super().clean()
        if dados.get("situacao") == "apareceu":
            data = dados.get("data") or self.hoje
            if data > self.hoje:
                self.add_error("data", "A data não pode ser futura.")
            dados["data"] = data
        else:
            dados["data"] = None
        return dados


_NUMERO_PARCELA = {"inputmode": "numeric", "maxlength": "2", "autocomplete": "off"}
_ERROS_PARCELA = {"required": "Informe a parcela.", "invalid": "Digite só números.",
                  "min_value": "Use um número a partir de %(limit_value)s.",
                  "max_value": "Use no máximo %(limit_value)s."}


class ParcelasEmAndamentoForm(SemDoisPontos, forms.Form):
    """Compra parcelada feita antes de usar o app, copiada da fatura do banco (ex.: RELÓGIO 03/04)."""

    cartao = forms.ModelChoiceField(label="Cartão", queryset=Cartao.objects.none(), empty_label=None)
    descricao = forms.CharField(label="Descrição", max_length=120, widget=forms.TextInput(attrs={"placeholder": "relógio"}))
    valor_parcela = CampoDinheiro(
        label="Valor da parcela", required=True,
        help_text="O valor de uma parcela, como aparece na fatura.",
    )
    parcela_atual = forms.IntegerField(
        label="Parcela desta fatura", min_value=2, max_value=48,
        error_messages={**_ERROS_PARCELA, "min_value": PRIMEIRA_PARCELA},
        widget=forms.TextInput(attrs={**_NUMERO_PARCELA, "placeholder": "3"}),
    )
    total_parcelas = forms.IntegerField(
        label="De quantas", min_value=2, max_value=48, error_messages=_ERROS_PARCELA,
        widget=forms.TextInput(attrs={**_NUMERO_PARCELA, "placeholder": "4"}),
    )
    # Só é perguntado quando o cartão tem uma fatura que já fechou e ainda não venceu:
    # aí a parcela pode estar nela ou na aberta (um mês de diferença).
    fatura = forms.ChoiceField(
        label="Qual o vencimento da fatura onde você viu essa parcela?", widget=forms.RadioSelect, required=False,
        choices=[("fechada", "fechada"), ("aberta", "aberta")],
        help_text="Confira a data de vencimento no app do banco.",
    )

    def __init__(self, *args, usuario, faturas_em_aberto=None, **kwargs):
        """faturas_em_aberto: {id do cartão: (ciclo da fechada que ainda não venceu ou None, ciclo aberto)}."""
        super().__init__(*args, **kwargs)
        self.fields["cartao"].queryset = Cartao.objects.do_usuario(usuario)
        self.fields["cartao"].label_from_instance = lambda c: f"@{c.apelido}"
        self.faturas_em_aberto = faturas_em_aberto or {}

    def clean(self):
        dados = super().clean()
        atual, total = dados.get("parcela_atual"), dados.get("total_parcelas")
        if atual and total and atual > total:
            self.add_error("parcela_atual", "A parcela desta fatura não pode passar do total.")
        cartao = dados.get("cartao")
        fechada = cartao and self.faturas_em_aberto.get(cartao.pk, (None, None))[0]
        if not fechada:
            dados["fatura"] = "aberta"  # não há dúvida: só a aberta está por pagar
        elif dados.get("fatura") not in ("aberta", "fechada"):
            self.add_error("fatura", "Escolha em qual fatura você viu a parcela.")
        return dados


class CorrigirParcelasEmAndamentoForm(SemDoisPontos, forms.Form):
    descricao = forms.CharField(label="Descrição", max_length=120)
    valor_parcela = CampoDinheiro(label="Valor da parcela", required=True)
    total_parcelas = forms.IntegerField(
        label="Total de parcelas", min_value=2, max_value=48, error_messages=_ERROS_PARCELA,
        widget=forms.TextInput(attrs=_NUMERO_PARCELA),
    )
    categoria = forms.ChoiceField(label="Categoria")

    def __init__(self, *args, compra, **kwargs):
        kwargs.setdefault("initial", {
            "descricao": compra.descricao,
            "valor_parcela": _como_texto(compra.valor_parcela_centavos),
            "total_parcelas": compra.quantidade_parcelas,
            "categoria": str(Categoria(compra.categoria, compra.subcategoria or None)),
        })
        super().__init__(*args, **kwargs)
        self.fields["categoria"].choices = [(str(c), str(c)) for c in todas_as_categorias()]

    def clean_categoria(self):
        categoria = categoria_por_texto(self.cleaned_data["categoria"])
        if categoria is None:
            raise forms.ValidationError("Escolha uma categoria da lista.")
        return categoria


class ImportarFaturaForm(SemDoisPontos, forms.Form):
    """Fatura em PDF do banco. O arquivo e a senha só são usados na leitura, na memória."""

    cartao = forms.ModelChoiceField(label="Cartão", queryset=Cartao.objects.none(), empty_label=None)
    arquivo = forms.FileField(
        label="Fatura em PDF",
        error_messages={"required": "Escolha o arquivo da fatura.", "empty": "O arquivo está vazio."},
        widget=forms.ClearableFileInput(attrs={"accept": "application/pdf,.pdf"}),
    )
    senha = forms.CharField(
        label="Senha do arquivo", required=False, strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "off", "inputmode": "numeric"}),
        help_text="A do PDF, que o banco informa (no XP, costumam ser os primeiros dígitos do CPF). Não fica guardada.",
    )

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["cartao"].queryset = Cartao.objects.do_usuario(usuario)
        self.fields["cartao"].label_from_instance = lambda c: f"@{c.apelido}"
