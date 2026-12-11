"""Telas de faturas e cartões.

Regra de segurança: todo cartão vem de Cartao.objects.do_usuario(request.user).
Um id de outra pessoa resulta em 404, sem revelar que o cartão existe.
"""

from datetime import date
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from nucleo.ciclos import ConfigCartao, ConfiguracaoInvalida, ciclo_posterior, enquadrar_compra

from .correcoes import alerta_de_meta
from .bancos import BANCOS, CORES_CLARAS, ESCOLHAS_BANCO
from .forms import NovoCartaoForm, ParcelasEmAndamentoForm, PersonalizarCartaoForm, RegistrarForm
from .models import Cartao, Estorno, Fatura, Parcela
from .saldos import saldo_da_fatura
from .servicos import (
    cadastrar_cartao, definir_cartao_padrao, hoje_do_usuario, personalizar_cartao,
    cartao_sem_historico, excluir_cartao, registrar_parcelas_em_andamento, registrar_texto, simular_troca,
)
from nucleo.dinheiro import formatar_brl

SESSAO_ULTIMO_CARTAO = "ultimo_cartao_id"
SESSAO_ULTIMO_REGISTRO = "ultimo_registro"
MESES_NAVEGAVEIS = 60


def _cartao_escolhido(request, cartoes):
    """Cartão pedido na URL; senão o último usado; senão o padrão."""
    por_apelido = {c.apelido: c for c in cartoes}
    por_id = {c.pk: c for c in cartoes}
    return (
        por_apelido.get(request.GET.get("cartao", ""))
        or por_id.get(request.session.get(SESSAO_ULTIMO_CARTAO))
        or next((c for c in cartoes if c.padrao), None)
        or cartoes[0]
    )


def _ciclo_da_referencia(linha, hoje, ref: str):
    """'2027-02' -> ciclo com vencimento em fevereiro de 2027. Inválido -> ciclo atual."""
    atual = enquadrar_compra(linha, hoje).ciclo
    try:
        ano, mes = (int(p) for p in ref.split("-"))
        distancia = (ano * 12 + mes) - (atual.vencimento.year * 12 + atual.vencimento.month)
    except (ValueError, AttributeError):
        return atual, atual
    if abs(distancia) > MESES_NAVEGAVEIS:
        return atual, atual
    return atual, ciclo_posterior(linha, atual, distancia)


def _dados_da_fatura(cartao, hoje, ref):
    linha = cartao.linha
    atual, ciclo = _ciclo_da_referencia(linha, hoje, ref)
    fatura = Fatura.objects.filter(cartao=cartao, vencimento=ciclo.vencimento).first()
    saldo = saldo_da_fatura(cartao, ciclo.vencimento)
    total = saldo.total

    if ciclo.vencimento == atual.vencimento:
        situacao = "aberta"
    elif ciclo.vencimento < atual.vencimento:
        situacao = "fechada"
    else:
        situacao = "futura"

    lancamentos = (
        Parcela.objects.filter(fatura=fatura).select_related("compra").order_by(
            "-compra__data_compra", "-compra__registrado_em", "numero"
        )
        if fatura else Parcela.objects.none()
    )
    comprometido = Parcela.objects.filter(
        fatura__cartao=cartao, fatura__vencimento__gt=atual.vencimento
    ).aggregate(t=Sum("valor_centavos"))["t"] or 0

    estornos_fatura = list(fatura.estornos.all()) if fatura else []
    estornos_pendentes = list(Estorno.objects.filter(cartao=cartao, fatura__isnull=True).select_related("compra"))
    meta = cartao.meta_centavos
    anterior = ciclo_posterior(linha, ciclo, -1)
    seguinte = ciclo_posterior(linha, ciclo, 1)
    return {
        "ciclo": ciclo,
        "situacao": situacao,
        "fatura": fatura,
        "total": total,
        "saldo_inicial": fatura.saldo_inicial_centavos if fatura else 0,
        "credito_anterior": saldo.credito_anterior,
        "credito_seguinte": saldo.credito_seguinte,
        "lancamentos": lancamentos,
        "estornos_fatura": estornos_fatura,
        "estornos_pendentes": estornos_pendentes,
        "comprometido_futuro": comprometido,
        "meta": meta,
        "meta_percentual": (total * 100 // meta) if meta else None,
        "meta_disponivel": max(meta - total, 0) if meta else None,
        "meta_excedente": max(total - meta, 0) if meta else None,
        "dias_fechamento": (ciclo.fechamento - hoje).days if situacao == "aberta" else None,
        "dias_vencimento": (ciclo.vencimento - hoje).days if situacao != "fechada" else None,
        "ciclo_anterior": anterior,
        "ciclo_seguinte": seguinte,
        "ref_anterior": _ref(anterior),
        "ref_seguinte": _ref(seguinte),
        "ref_atual": _ref(atual),
    }


def _ref(ciclo) -> str:
    return f"{ciclo.vencimento:%Y-%m}"


@login_required
def painel(request, form=None):
    cartoes = list(Cartao.objects.do_usuario(request.user))
    if not cartoes:
        return render(request, "faturas/sem_cartao.html")

    cartao = _cartao_escolhido(request, cartoes)
    hoje = hoje_do_usuario(request.user)
    if form is None:
        form = RegistrarForm(usuario=request.user, initial={"cartao": cartao})

    contexto = {
        "cartoes": cartoes,
        "cartao": cartao,
        "form": form,
        "registro": request.session.pop(SESSAO_ULTIMO_REGISTRO, None),
        "hoje": hoje,
    }
    contexto.update(_dados_da_fatura(cartao, hoje, request.GET.get("ref", "")))
    return render(request, "faturas/painel.html", contexto)


@login_required
@require_POST
def registrar(request):
    form = RegistrarForm(request.POST, usuario=request.user)
    if not form.is_valid():
        return painel(request, form=form)

    usuario = request.user
    fuso = form.cleaned_data["fuso"]
    if fuso and fuso != usuario.fuso_horario:
        usuario.fuso_horario = fuso
        usuario.save(update_fields=["fuso_horario"])

    cartao = form.cleaned_data["cartao"]
    request.session[SESSAO_ULTIMO_CARTAO] = cartao.pk
    resultado = registrar_texto(
        usuario, form.cleaned_data["texto"],
        cartao_padrao=cartao, confirmar_duplicadas=form.cleaned_data["confirmar"],
        confirmar_antigas=form.cleaned_data["confirmar_antigas"],
    )

    # Guarda o resumo na sessão e redireciona: recarregar a página não registra de novo.
    request.session[SESSAO_ULTIMO_REGISTRO] = {
        "compras": [_resumo(r) for r in resultado.registradas],
        "erros": [{"linha": e.linha, "motivo": e.motivo} for e in resultado.erros],
        "duplicadas": resultado.duplicadas,
        "antigas": [_antiga(a) for a in resultado.antigas],
        "texto_pendente": form.cleaned_data["texto"] if resultado.precisa_confirmar else "",
    }
    # Se tudo caiu em outro cartão (via @apelido), mostra a fatura desse cartão.
    usados = {r.compra.cartao for r in resultado.registradas}
    destino = usados.pop() if len(usados) == 1 else cartao
    request.session[SESSAO_ULTIMO_CARTAO] = destino.pk
    return redirect(f"{reverse('faturas:painel')}?cartao={destino.apelido}")


def _antiga(a) -> dict:
    """Compra de antes do cadastro do cartão, com o link para cadastrá-la como parcela em andamento."""
    dados = {"cartao": a.cartao, "descricao": a.descricao}
    if a.parcelas > 1:
        dados.update(total_parcelas=a.parcelas, valor_parcela=formatar_brl(a.valor_parcela_centavos).replace("R$ ", ""))
    return {"linha": a.linha, "link": f"{reverse('faturas:parcelas_em_andamento')}?{urlencode(dados)}"}


def _resumo(r) -> dict:
    compra, cartao = r.compra, r.compra.cartao
    meta = cartao.meta_centavos
    return {
        "descricao": compra.descricao,
        "categoria": f"{compra.categoria} — {compra.subcategoria}" if compra.subcategoria else compra.categoria,
        "cartao": cartao.apelido,
        "data": compra.data_compra.strftime("%d/%m/%Y"),
        "valor_total": compra.valor_total_centavos,
        "parcelas": compra.quantidade_parcelas,
        "parcela_inicial": compra.parcela_inicial,
        "separado_do_saldo": r.separado_do_saldo,
        "valor_nesta_fatura": r.valor_nesta_fatura,
        "comprometido_futuro": r.comprometido_futuro,
        "fatura": r.fatura.vencimento.strftime("%m/%Y"),
        "antes": r.total_fatura_antes,
        "depois": r.total_fatura_depois,
        "duvida_fechamento": compra.duvida_fechamento,
        "meta": meta,
        "meta_disponivel": (meta - r.total_fatura_depois) if meta else None,
        "meta_percentual": (r.total_fatura_depois * 100 // meta) if meta else None,
        "alerta": _alerta(r.total_fatura_antes, r.total_fatura_depois, meta),
    }


def _alerta(antes, depois, meta):
    alerta = alerta_de_meta(antes, depois, meta)
    return {"texto": alerta.texto, "nivel": alerta.nivel} if alerta else None


# ---------- Cartões ----------

@login_required
def cartoes(request):
    return render(request, "faturas/cartoes.html", {"cartoes": Cartao.objects.do_usuario(request.user)})


@login_required
@require_http_methods(["GET", "POST"])
def novo_cartao(request):
    form = NovoCartaoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            cartao = cadastrar_cartao(
                request.user,
                **form.dados_do_cartao(),
                saldo_inicial_centavos=form.cleaned_data["saldo_inicial"] or 0,
                saldo_inicial_referencia=hoje_do_usuario(request.user),
            )
        except ValidationError as erro:
            _copiar_erros(form, erro)
        else:
            messages.success(request, f"Cartão @{cartao.apelido} cadastrado.")
            return redirect(f"{reverse('faturas:parcelas_em_andamento')}?cartao={cartao.apelido}&novo=1")
    return render(request, "faturas/cartao_form.html", {
        "form": form, "titulo": "Novo cartão", "previa": _previa_do_formulario(form), **_dados_visuais(),
    })


@login_required
@require_http_methods(["GET", "POST"])
def parcelas_em_andamento(request):
    """Compras parceladas feitas antes de usar o app: só as parcelas que ainda faltam entram."""
    cartoes = list(Cartao.objects.do_usuario(request.user))
    if not cartoes:
        return redirect("faturas:novo_cartao")
    escolhido = _cartao_escolhido(request, cartoes)
    inicial = {"cartao": escolhido}
    for campo in ("descricao", "valor_parcela", "total_parcelas"):  # vindo do aviso de compra antiga
        if request.GET.get(campo):
            inicial[campo] = request.GET[campo][:120]
    hoje = hoje_do_usuario(request.user)
    em_aberto = {c.pk: _faturas_em_aberto(c, hoje) for c in cartoes}
    form = ParcelasEmAndamentoForm(request.POST or None, usuario=request.user, initial=inicial,
                                   faturas_em_aberto=em_aberto)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            r = registrar_parcelas_em_andamento(
                request.user, d["cartao"], descricao=d["descricao"], valor_parcela_centavos=d["valor_parcela"],
                parcela_atual=d["parcela_atual"], total_parcelas=d["total_parcelas"],
                hoje=hoje, na_fatura_fechada=d["fatura"] == "fechada",
            )
        except ValidationError as erro:
            _copiar_erros(form, erro)
        else:
            c = r.compra
            faltam = c.quantidade_parcelas - c.parcela_inicial + 1
            messages.success(request, (
                f"{c.descricao}: {faltam} parcela{'s' if faltam > 1 else ''} de "
                f"{formatar_brl(c.valor_parcela_centavos)} cadastrada{'s' if faltam > 1 else ''}, "
                f"da {c.parcela_inicial}ª à {c.quantidade_parcelas}ª."
                + (f" {formatar_brl(r.separado_do_saldo)} já estavam no valor atual da fatura "
                   f"e foram separados, para não contar duas vezes."
                   if r.separado_do_saldo else "")
            ))
            return redirect(f"{reverse('faturas:parcelas_em_andamento')}?cartao={c.cartao.apelido}")
    cadastradas = (
        Parcela.objects.filter(compra__cartao__usuario=request.user, compra__parcela_inicial__gt=1,
                               compra__cancelada_em__isnull=True)
        .select_related("compra", "compra__cartao", "fatura").order_by("compra_id", "numero")
    )
    compras = {}
    for p in cadastradas:
        compras.setdefault(p.compra, []).append(p)
    return render(request, "faturas/parcelas_em_andamento.html", {
        "form": form,
        "novo": request.GET.get("novo") == "1",
        "escolhido": escolhido,
        # Para a pergunta da fatura: vencimentos de cada cartão (o script troca ao mudar o cartão).
        "cartao_atual": (atual := _cartao_do_form(form, escolhido, cartoes)),
        "fechada_atual": em_aberto[atual.pk][0],
        "aberta_atual": em_aberto[atual.pk][1],
        "opcoes_fatura": [
            {"cartao": pk, "fechada": f.vencimento.strftime("%d/%m") if f else "", "aberta": a.vencimento.strftime("%d/%m")}
            for pk, (f, a) in em_aberto.items()
        ],
        "em_andamento": [{"compra": c, "ultima": ps[-1], "faltam": len(ps)} for c, ps in compras.items()],
    })


def _cartao_do_form(form, escolhido, cartoes):
    valor = str(form["cartao"].value() or "")
    return next((c for c in cartoes if str(c.pk) == valor), escolhido)


def _faturas_em_aberto(cartao, hoje):
    """(fatura que já fechou e ainda não venceu, ou None; fatura aberta)."""
    linha = cartao.linha
    aberta = linha.enquadrar(hoje).ciclo
    fechada = linha.deslocar(aberta, -1)
    return (fechada if fechada.vencimento >= hoje else None), aberta


def _dados_visuais() -> dict:
    """O que o script da prévia precisa: textura padrão de cada banco e cores de fundo claro."""
    return {
        "texturas_dos_bancos": ",".join(f"{b.chave}:{b.textura}" for b in BANCOS),
        "cores_claras": ",".join(sorted(CORES_CLARAS)),
    }


def _previa_do_formulario(form, cartao=None) -> dict:
    """Dados para desenhar a prévia do cartão com o que está no formulário."""
    def valor(nome):
        if nome not in form.fields:
            return ""
        return str(form[nome].value() or "").strip()[:30]
    banco = valor("banco")
    antes = valor("dias_antes_vencimento") if valor("tipo_fechamento") == "antes" else ""
    return {
        "apelido": valor("apelido").lower().lstrip("@"),
        "instituicao": valor("instituicao") if banco in ("", "outro") else dict(ESCOLHAS_BANCO).get(banco, ""),
        "banco": banco,
        "cor": valor("cor"),
        "textura": valor("textura"),
        "dia_fechamento": "" if antes else valor("dia_fechamento"),
        "dias_antes_vencimento": antes,
        "dia_vencimento": valor("dia_vencimento"),
        "meta_centavos": cartao.meta_centavos if cartao else None,
        "padrao": cartao.padrao if cartao else False,
    }


def _copiar_erros(form, erro: ValidationError) -> None:
    """Mostra no formulário os erros vindos da regra de cadastro."""
    if not hasattr(erro, "error_dict"):
        for mensagem in erro.messages:
            form.add_error(None, mensagem)
        return
    for campo, lista in erro.message_dict.items():
        destino = campo if campo in form.fields else None
        for mensagem in lista:
            form.add_error(destino, mensagem)


@login_required
@require_http_methods(["GET", "POST"])
def editar_cartao(request, pk):
    """Personalizar cartão: aparência, identificação, datas, meta e limite."""
    cartao = get_object_or_404(Cartao.objects.do_usuario(request.user), pk=pk)
    hoje = hoje_do_usuario(request.user)
    form = PersonalizarCartaoForm(request.POST or None, cartao=cartao)
    if request.method == "POST" and form.is_valid():
        try:
            troca = personalizar_cartao(request.user, cartao, hoje, **form.dados_do_cartao())
        except ValidationError as erro:
            _copiar_erros(form, erro)
        else:
            cartao.refresh_from_db()
            texto = f"Cartão @{cartao.apelido} atualizado."
            if troca:
                texto += " " + _frase_inicio(troca)
            messages.success(request, texto)
            return redirect("faturas:cartoes")

    return render(request, "faturas/cartao_form.html", {
        "form": form,
        "titulo": "Personalizar cartão",
        "cartao": cartao,
        "previa": _previa_do_formulario(form, cartao),
        "aviso_datas": _aviso_datas(cartao, hoje, _config_do_formulario(form)),
        **_dados_visuais(),
    })


@login_required
@require_GET
def simular_datas(request, pk):
    """Usado pelo formulário: a partir de qual fatura as datas digitadas valeriam. Não grava nada."""
    cartao = get_object_or_404(Cartao.objects.do_usuario(request.user), pk=pk)
    config = _config_de(request.GET)
    return JsonResponse({"texto": _aviso_datas(cartao, hoje_do_usuario(request.user), config)})


def _config_de(valores) -> ConfigCartao | None:
    """Regra de datas a partir dos campos do formulário; None se algo estiver faltando ou inválido."""
    def numero(nome):
        texto = str(valores.get(nome) or "").strip()
        return int(texto) if texto.isdigit() and len(texto) <= 2 else None
    antes = valores.get("tipo_fechamento") == "antes"
    try:
        return ConfigCartao(
            dia_fechamento=None if antes else numero("dia_fechamento"),
            dia_vencimento=numero("dia_vencimento") or 0,
            fechamento_vai_para_seguinte=valores.get("compras_no_dia_do_fechamento", "seguinte") != "atual",
            dias_antes_vencimento=numero("dias_antes_vencimento") if antes else None,
        )
    except ConfiguracaoInvalida:
        return None


def _config_do_formulario(form) -> ConfigCartao | None:
    if not form.is_bound:
        return None
    return _config_de(form.data)


@login_required
@require_http_methods(["GET", "POST"])
def excluir_cartao_view(request, pk):
    cartao = get_object_or_404(Cartao.objects.do_usuario(request.user), pk=pk)
    if request.method == "POST":
        apelido = cartao.apelido
        excluir_cartao(request.user, cartao)
        messages.success(request, f"Cartão @{apelido} excluído, com todas as compras e faturas dele.")
        return redirect("faturas:cartoes")
    return render(request, "faturas/cartao_excluir.html", {
        "cartao": cartao,
        "compras": cartao.compras.filter(cancelada_em__isnull=True).count(),
        "faturas": cartao.faturas.count(),
    })


def _frase_inicio(troca) -> str:
    if troca.correcao:
        return "Como o cartão ainda não tem compras, as novas datas valem para todas as faturas."
    venc = troca.primeira_nova.vencimento
    return f"As novas datas valem a partir da fatura de {_nome_mes(venc)}, que vence em {venc:%d/%m/%Y}."


def _aviso_datas(cartao, hoje, config) -> str:
    if cartao_sem_historico(cartao):
        return "Como o cartão ainda não tem compras, se mudar as datas elas valem para todas as faturas."
    aberta = enquadrar_compra(cartao.linha, hoje).ciclo
    preservado = (
        f"A fatura aberta (vence em {aberta.vencimento:%d/%m/%Y}) e as compras já lançadas não mudam. "
        "Parcelas futuras passam para as novas datas."
    )
    troca = simular_troca(cartao, hoje, config) if config else None
    if troca is not None and troca.correcao:
        return _frase_inicio(troca)
    if troca is None:
        return f"Se mudar as datas, as novas valem a partir da próxima fatura. {preservado}"
    return f"{_frase_inicio(troca)} {preservado}"


MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]


def _nome_mes(data) -> str:
    return MESES[data.month - 1]


@login_required
@require_POST
def tornar_padrao(request, pk):
    cartao = get_object_or_404(Cartao.objects.do_usuario(request.user), pk=pk)
    definir_cartao_padrao(request.user, cartao)
    messages.success(request, f"@{cartao.apelido} agora é o cartão padrão.")
    return redirect("faturas:cartoes")
