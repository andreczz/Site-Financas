"""Operações de cartões e compras.

As telas (etapa 5) só devem gravar dados por estas funções. Todas recebem o
usuário logado e conferem que cada cartão pertence a ele.
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from zoneinfo import ZoneInfo

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from nucleo.ciclos import Ciclo, ConfigCartao, ConfiguracaoInvalida, Linha, RegraAntiga, enquadrar_compra
from nucleo.dinheiro import formatar_brl
from nucleo.interpretador import ErroInterpretacao, interpretar
from nucleo.categorias import Categoria, categorizar
from nucleo.parcelas import ParcelamentoInvalido, gerar_parcelas, gerar_parcelas_em_andamento

from .bancos import deduzir_banco, nome_do_banco, textura_padrao
from .models import (
    MAX_CARTOES_POR_USUARIO, Cartao, Compra, Fatura, Parcela, RegraAnterior, normalizar_apelido,
)

TAMANHO_MAXIMO_TEXTO = 5000
MAX_COMPRAS_POR_MENSAGEM = 50


# ---------- Datas ----------

def hoje_do_usuario(usuario, agora: datetime | None = None) -> date:
    agora = agora or timezone.now()
    return agora.astimezone(ZoneInfo(usuario.fuso_horario)).date()


# ---------- Cartões ----------

def _garantir_dono(usuario, cartao: Cartao) -> None:
    if cartao.usuario_id != usuario.pk:
        raise PermissionDenied("Cartão não pertence a este usuário.")


def obter_fatura(cartao: Cartao, ciclo: Ciclo) -> Fatura:
    fatura, _ = Fatura.objects.get_or_create(
        cartao=cartao, vencimento=ciclo.vencimento, defaults={"fechamento": ciclo.fechamento}
    )
    return fatura


@transaction.atomic
def cadastrar_cartao(
    usuario,
    *,
    apelido: str,
    instituicao: str = "",
    dia_fechamento: int | None = None,
    dia_vencimento: int,
    banco: str = "",
    cor: str = "",
    textura: str = "",
    dias_antes_vencimento: int | None = None,
    compras_no_dia_do_fechamento: str = Cartao.NoDiaDoFechamento.SEGUINTE,
    limite_centavos: int | None = None,
    meta_centavos: int | None = None,
    padrao: bool = False,
    saldo_inicial_centavos: int = 0,
    saldo_inicial_referencia: date | None = None,
) -> Cartao:
    """Cria o cartão. O primeiro cartão da pessoa vira o padrão automaticamente.
    O saldo inicial (valor que a fatura já tinha) entra na fatura da data de referência."""
    if Cartao.objects.do_usuario(usuario).count() >= MAX_CARTOES_POR_USUARIO:
        raise ValidationError(f"Limite de {MAX_CARTOES_POR_USUARIO} cartões por conta.")

    primeiro = not Cartao.objects.do_usuario(usuario).exists()
    apelido = normalizar_apelido(apelido)
    if Cartao.objects.do_usuario(usuario).filter(apelido=apelido).exists():
        raise ValidationError({"apelido": "Você já tem um cartão com esse apelido."})
    banco = banco or deduzir_banco(instituicao)
    instituicao = (instituicao or "").strip() or nome_do_banco(banco)
    if dias_antes_vencimento:
        dia_fechamento = None
    cartao = Cartao(
        usuario=usuario,
        apelido=apelido,
        instituicao=instituicao,
        banco=banco,
        cor=cor,
        textura=textura or textura_padrao(banco),
        dia_fechamento=dia_fechamento,
        dias_antes_vencimento=dias_antes_vencimento or None,
        dia_vencimento=dia_vencimento,
        compras_no_dia_do_fechamento=compras_no_dia_do_fechamento,
        limite_centavos=limite_centavos,
        meta_centavos=meta_centavos,
        padrao=False,
    )
    cartao.full_clean()  # valida tudo, inclusive apelido repetido
    cartao.save()
    if padrao or primeiro:
        definir_cartao_padrao(usuario, cartao)

    if saldo_inicial_centavos:
        if saldo_inicial_centavos < 0:
            raise ValidationError("O saldo inicial não pode ser negativo.")
        referencia = saldo_inicial_referencia or hoje_do_usuario(usuario)
        fatura = obter_fatura(cartao, enquadrar_compra(cartao.linha, referencia).ciclo)
        fatura.saldo_inicial_centavos = saldo_inicial_centavos
        fatura.saldo_inicial_referencia = referencia
        fatura.full_clean()
        fatura.save()
    return cartao


CAMPOS_DO_CICLO = ("dia_fechamento", "dias_antes_vencimento", "dia_vencimento", "compras_no_dia_do_fechamento")


@dataclass(frozen=True)
class TrocaDeDatas:
    """Resultado de uma troca de datas: a última fatura com as datas antigas e a primeira com as novas."""

    ultima_antiga: Ciclo | None
    primeira_nova: Ciclo
    # Cartão ainda sem compras: as datas foram corrigidas para todas as faturas.
    correcao: bool = False


def cartao_sem_historico(cartao: Cartao) -> bool:
    """Nenhuma compra registrada: mudar as datas é corrigir o cadastro, não uma troca do banco."""
    return not Compra.objects.filter(cartao=cartao).exists()


@transaction.atomic
def personalizar_cartao(usuario, cartao: Cartao, hoje: date, **dados) -> TrocaDeDatas | None:
    """Grava aparência, identificação, meta, limite e datas do cartão.

    Troca de datas: a fatura aberta hoje e as anteriores não mudam. As novas
    datas valem a partir da fatura seguinte. Faturas futuras que já têm
    parcelas são remanejadas para as novas datas, na mesma ordem.
    """
    _garantir_dono(usuario, cartao)
    original, cartao = cartao, Cartao.objects.select_for_update().get(pk=cartao.pk)
    try:
        return _personalizar(cartao, hoje, dados, usuario)
    finally:
        original.refresh_from_db()


def _personalizar(cartao: Cartao, hoje: date, dados: dict, usuario) -> "TrocaDeDatas | None":
    if dados.get("dias_antes_vencimento"):
        dados["dia_fechamento"] = None
    else:
        dados["dias_antes_vencimento"] = None

    if "apelido" in dados:
        dados["apelido"] = normalizar_apelido(dados["apelido"])
        repetido = Cartao.objects.do_usuario(usuario).filter(apelido=dados["apelido"]).exclude(pk=cartao.pk)
        if repetido.exists():
            raise ValidationError({"apelido": "Você já tem um cartão com esse apelido."})
    if "banco" in dados and not (dados.get("instituicao") or "").strip():
        dados["instituicao"] = nome_do_banco(dados["banco"]) or cartao.instituicao

    linha_antiga = cartao.linha
    regra_antiga = cartao.config
    for campo, valor in dados.items():
        setattr(cartao, campo, valor)
    cartao.full_clean()
    if cartao.config == regra_antiga:
        cartao.save()
        return None

    aberta = linha_antiga.enquadrar(hoje).ciclo
    if cartao_sem_historico(cartao):
        return _corrigir_datas(cartao, hoje, linha_antiga, aberta)
    # Posição de cada fatura futura na sequência antiga (1 = a seguinte à aberta).
    futuras = list(Fatura.objects.filter(cartao=cartao, vencimento__gt=aberta.vencimento).order_by("vencimento"))
    posicoes = {}
    ciclo, passo = aberta, 0
    while futuras and passo < 600 and len(posicoes) < len(futuras):
        passo += 1
        ciclo = linha_antiga.deslocar(ciclo, 1)
        posicoes[ciclo.vencimento] = passo

    # Se a regra atual ainda não chegou a valer (troca repetida na mesma fatura), só é substituída.
    ultima = cartao.regras_antigas.order_by("-ultimo_vencimento").first()
    if not (ultima and ultima.ultimo_vencimento == aberta.vencimento):
        RegraAnterior.objects.create(
            cartao=cartao,
            dia_fechamento=regra_antiga.dia_fechamento,
            dias_antes_vencimento=regra_antiga.dias_antes_vencimento,
            dia_vencimento=regra_antiga.dia_vencimento,
            compras_no_dia_do_fechamento=(
                Cartao.NoDiaDoFechamento.SEGUINTE if regra_antiga.fechamento_vai_para_seguinte
                else Cartao.NoDiaDoFechamento.ATUAL
            ),
            ultimo_fechamento=aberta.fechamento,
            ultimo_vencimento=aberta.vencimento,
        )
    cartao.save()

    linha_nova = cartao.linha
    for fatura in futuras:
        novo = linha_nova.deslocar(aberta, posicoes.get(fatura.vencimento, 1))
        fatura.fechamento, fatura.vencimento = novo.fechamento, novo.vencimento
        fatura.save(update_fields=["fechamento", "vencimento"])
    return TrocaDeDatas(ultima_antiga=aberta, primeira_nova=linha_nova.deslocar(aberta, 1))


def _corrigir_datas(cartao: Cartao, hoje: date, linha_antiga: Linha, aberta: Ciclo) -> TrocaDeDatas:
    """Sem compras, nada depende das datas antigas: elas somem e as novas valem para tudo.
    As faturas que já existem (com o valor atual informado) mantêm a posição em relação à aberta."""
    faturas = list(Fatura.objects.filter(cartao=cartao).order_by("vencimento"))
    posicoes = {}
    for fatura in faturas:
        ciclo, passo = aberta, 0
        sentido = 1 if fatura.vencimento >= aberta.vencimento else -1
        while ciclo.vencimento != fatura.vencimento and abs(passo) < 600:
            passo += sentido
            ciclo = linha_antiga.deslocar(aberta, passo)
        posicoes[fatura.pk] = passo
    cartao.save()
    cartao.regras_antigas.all().delete()
    linha_nova = cartao.linha
    nova_aberta = linha_nova.enquadrar(hoje).ciclo
    novos = {f.pk: linha_nova.deslocar(nova_aberta, posicoes[f.pk]) for f in faturas}
    # Na ordem certa, para nenhuma fatura ocupar por um instante o vencimento de outra.
    adiante = any(novos[f.pk].vencimento > f.vencimento for f in faturas)
    for fatura in (reversed(faturas) if adiante else faturas):
        fatura.fechamento, fatura.vencimento = novos[fatura.pk].fechamento, novos[fatura.pk].vencimento
        fatura.save(update_fields=["fechamento", "vencimento"])
    return TrocaDeDatas(ultima_antiga=None, primeira_nova=nova_aberta, correcao=True)


def simular_troca(cartao: Cartao, hoje: date, nova: ConfigCartao) -> TrocaDeDatas | None:
    """A partir de qual fatura as novas datas valeriam, sem gravar nada. None se nada muda."""
    if nova == cartao.config:
        return None
    if cartao_sem_historico(cartao):
        return TrocaDeDatas(ultima_antiga=None, primeira_nova=Linha(nova, []).enquadrar(hoje).ciclo, correcao=True)
    linha = cartao.linha
    aberta = linha.enquadrar(hoje).ciclo
    antigas = list(linha.antigas)
    if not (antigas and antigas[-1].ultimo.vencimento == aberta.vencimento):
        antigas.append(RegraAntiga(cartao.config, aberta))
    return TrocaDeDatas(ultima_antiga=aberta, primeira_nova=Linha(nova, antigas).deslocar(aberta, 1))


@transaction.atomic
def definir_cartao_padrao(usuario, cartao: Cartao) -> None:
    _garantir_dono(usuario, cartao)
    Cartao.objects.do_usuario(usuario).filter(padrao=True).exclude(pk=cartao.pk).update(padrao=False)
    Cartao.objects.filter(pk=cartao.pk).update(padrao=True)
    cartao.padrao = True


@transaction.atomic
def excluir_cartao(usuario, cartao: Cartao) -> None:
    """Apaga o cartão e tudo dele (faturas, compras, parcelas, estornos e histórico).
    Se era o padrão, o próximo cartão da lista passa a ser."""
    from .models import Estorno

    _garantir_dono(usuario, cartao)
    era_padrao = cartao.padrao
    Estorno.objects.filter(cartao=cartao).delete()
    Parcela.objects.filter(compra__cartao=cartao).delete()
    Compra.objects.filter(cartao=cartao).delete()  # o histórico sai junto (cascata)
    Fatura.objects.filter(cartao=cartao).delete()
    cartao.delete()  # as regras antigas saem junto (cascata)
    if era_padrao:
        proximo = Cartao.objects.do_usuario(usuario).order_by("apelido").first()
        if proximo:
            definir_cartao_padrao(usuario, proximo)


# ---------- Compras ----------

@dataclass(frozen=True)
class CompraRegistrada:
    compra: Compra
    fatura: Fatura                # fatura da 1ª parcela
    valor_nesta_fatura: int       # 1ª parcela (ou valor total, se à vista)
    total_fatura_antes: int
    total_fatura_depois: int
    comprometido_futuro: int      # soma das parcelas seguintes
    separado_do_saldo: int = 0    # parcelas em andamento: quanto já estava no valor inicial da fatura


@dataclass(frozen=True)
class CompraAntiga:
    """Compra com data de antes do cadastro do cartão (a tela pergunta o que fazer)."""

    linha: str
    descricao: str
    cartao: str
    parcelas: int
    valor_parcela_centavos: int


def _dia_do_cadastro(usuario, cartao: Cartao) -> date:
    return hoje_do_usuario(usuario, cartao.criado_em)


@dataclass
class ResultadoRegistro:
    registradas: list[CompraRegistrada] = field(default_factory=list)
    erros: list[ErroInterpretacao] = field(default_factory=list)
    # Compras repetidas na mesma mensagem: nada foi gravado; a tela pede confirmação.
    duplicadas: list[list[str]] = field(default_factory=list)
    # Compras de antes do cadastro do cartão: nada foi gravado; a tela pergunta o que fazer.
    antigas: list[CompraAntiga] = field(default_factory=list)

    @property
    def precisa_confirmar(self) -> bool:
        return bool(self.duplicadas or self.antigas)


def registrar_texto(
    usuario,
    texto: str,
    *,
    cartao_padrao: Cartao | None = None,
    confirmar_duplicadas: bool = False,
    confirmar_antigas: bool = False,
    agora: datetime | None = None,
) -> ResultadoRegistro:
    """Interpreta o texto e grava as compras.

    - Linhas com problema vão para `erros`; as demais são gravadas.
    - Se a mensagem tiver compras repetidas e `confirmar_duplicadas` for False,
      nada é gravado e `duplicadas` lista as linhas para a tela confirmar.
    - Cartão: o '@apelido' da linha; senão `cartao_padrao`; senão o padrão da conta.
    """
    resultado = ResultadoRegistro()
    texto = (texto or "").strip()
    if not texto:
        resultado.erros.append(ErroInterpretacao("", "Digite ao menos uma compra."))
        return resultado
    if len(texto) > TAMANHO_MAXIMO_TEXTO:
        resultado.erros.append(ErroInterpretacao("", "Texto longo demais. Envie em partes."))
        return resultado

    interpretado = interpretar(texto, hoje_do_usuario(usuario, agora))
    resultado.erros.extend(interpretado.erros)
    if len(interpretado.compras) > MAX_COMPRAS_POR_MENSAGEM:
        resultado.erros.append(
            ErroInterpretacao("", f"No máximo {MAX_COMPRAS_POR_MENSAGEM} compras por mensagem.")
        )
        return resultado

    grupos = interpretado.grupos_duplicados()
    if grupos and not confirmar_duplicadas:
        resultado.duplicadas = [
            [_linha_de(interpretado.compras[i]) for i in grupo] for grupo in grupos
        ]
        return resultado

    if cartao_padrao is not None:
        _garantir_dono(usuario, cartao_padrao)
    cartoes = {c.apelido: c for c in Cartao.objects.do_usuario(usuario)}
    # Sempre a versão gravada do cartão (datas podem ter mudado depois de o objeto ser carregado).
    por_id = {c.pk: c for c in cartoes.values()}
    padrao = (por_id.get(cartao_padrao.pk) if cartao_padrao else None) or next(
        (c for c in cartoes.values() if c.padrao), None
    )

    a_gravar = []
    for item in interpretado.compras:
        if item.apelido_cartao:
            cartao = cartoes.get(normalizar_apelido(item.apelido_cartao))
            if cartao is None:
                resultado.erros.append(ErroInterpretacao(
                    _linha_de(item), f"Não encontrei o cartão @{item.apelido_cartao}."
                ))
                continue
        elif padrao is None:
            resultado.erros.append(ErroInterpretacao(
                _linha_de(item), "Cadastre um cartão antes de registrar compras."
            ))
            continue
        else:
            cartao = padrao
        a_gravar.append((item, cartao))

    # Compra de antes do cadastro do cartão: pode já estar no valor atual da fatura.
    # Nada é gravado até a pessoa dizer se é parcela em andamento ou compra nova.
    hoje = hoje_do_usuario(usuario, agora)
    resultado.antigas = [
        CompraAntiga(
            linha=_linha_de(item), descricao=item.descricao, cartao=cartao.apelido,
            parcelas=item.parcelas, valor_parcela_centavos=item.valor_centavos // item.parcelas,
        )
        for item, cartao in a_gravar
        if not item.parcela_atual and item.data_compra < min(_dia_do_cadastro(usuario, cartao), hoje)
    ]
    if resultado.antigas and not confirmar_antigas:
        return resultado
    resultado.antigas = []

    with transaction.atomic():
        for item, cartao in a_gravar:
            if item.parcela_atual:
                try:
                    resultado.registradas.append(_gravar_em_andamento(
                        cartao, hoje, cartao.linha.enquadrar(hoje).ciclo, descricao=item.descricao,
                        valor_parcela_centavos=item.valor_centavos, parcela_atual=item.parcela_atual,
                        total_parcelas=item.parcelas, categoria=item.categoria,
                    ))
                except ValidationError as erro:
                    resultado.erros.append(ErroInterpretacao(_linha_de(item), " ".join(erro.messages)))
            else:
                resultado.registradas.append(_gravar_compra(cartao, item))
    return resultado


def _linha_de(item) -> str:
    if item.parcela_atual:
        return f"{item.descricao} {formatar_brl(item.valor_centavos)} parcela {item.parcela_atual}/{item.parcelas}"
    if item.parcelas > 1:
        return f"{item.descricao} {formatar_brl(item.valor_centavos)} em {item.parcelas}x"
    return f"{item.descricao} {formatar_brl(item.valor_centavos)}"


# ---------- Parcelas em andamento ----------

@transaction.atomic
def registrar_parcelas_em_andamento(
    usuario, cartao: Cartao, *, descricao: str, valor_parcela_centavos: int, parcela_atual: int,
    total_parcelas: int, hoje: date, na_fatura_fechada: bool = False, categoria: Categoria | None = None,
) -> CompraRegistrada:
    """Compra parcelada feita antes de usar o app: grava só as parcelas que ainda faltam.

    A `parcela_atual` aparece na fatura aberta ou, com `na_fatura_fechada`, na que fechou
    por último (a pessoa pode estar olhando a fatura que fechou e ainda vai pagar).
    """
    _garantir_dono(usuario, cartao)
    linha = cartao.linha
    ciclo = linha.enquadrar(hoje).ciclo
    if na_fatura_fechada:
        ciclo = linha.deslocar(ciclo, -1)
    descricao = (descricao or "").strip()[:120]
    if not descricao:
        raise ValidationError({"descricao": "Faltou a descrição."})
    return _gravar_em_andamento(
        cartao, hoje, ciclo, descricao=descricao, valor_parcela_centavos=valor_parcela_centavos,
        parcela_atual=parcela_atual, total_parcelas=total_parcelas, categoria=categoria or categorizar(descricao),
    )


def _gravar_em_andamento(
    cartao: Cartao, hoje: date, ciclo: Ciclo, *, descricao: str, valor_parcela_centavos: int,
    parcela_atual: int, total_parcelas: int, categoria: Categoria,
) -> CompraRegistrada:
    try:
        parcelas = gerar_parcelas_em_andamento(
            cartao.linha, ciclo, valor_parcela_centavos, parcela_atual, total_parcelas
        )
    except ParcelamentoInvalido as erro:
        raise ValidationError({"parcela_atual": str(erro)}) from None

    primeira_fatura = obter_fatura(cartao, ciclo)
    total_antes = primeira_fatura.total_centavos()
    compra = Compra(
        cartao=cartao,
        descricao=descricao,
        valor_total_centavos=valor_parcela_centavos * total_parcelas,
        quantidade_parcelas=total_parcelas,
        parcela_inicial=parcela_atual,
        data_compra=hoje,
        categoria=categoria.nome,
        subcategoria=categoria.subcategoria or "",
    )
    compra.full_clean()
    compra.save()
    separado = criar_parcelas_separando_do_saldo(compra, [
        Parcela(compra=compra, fatura=obter_fatura(cartao, p.ciclo), numero=p.numero, valor_centavos=p.valor_centavos)
        for p in parcelas
    ])
    return CompraRegistrada(
        compra=compra,
        fatura=primeira_fatura,
        valor_nesta_fatura=valor_parcela_centavos,
        total_fatura_antes=total_antes,
        total_fatura_depois=primeira_fatura.total_centavos(),
        comprometido_futuro=valor_parcela_centavos * (len(parcelas) - 1),
        separado_do_saldo=separado,
    )


def criar_parcelas_separando_do_saldo(compra: Compra, parcelas: list[Parcela]) -> int:
    """Grava parcelas de uma compra em andamento. Se a fatura tem valor inicial (o "valor atual"
    informado no cadastro do cartão), a parcela já estava nele: separa para não contar em dobro.
    Devolve quanto foi separado no total."""
    total = 0
    for parcela in parcelas:
        fatura = Fatura.objects.select_for_update().get(pk=parcela.fatura.pk)
        separar = min(fatura.saldo_inicial_centavos, parcela.valor_centavos)
        if separar:
            fatura.saldo_inicial_centavos -= separar
            fatura.save(update_fields=["saldo_inicial_centavos"])
            parcela.separado_do_saldo_centavos = separar
            total += separar
    Parcela.objects.bulk_create(parcelas)
    return total


def apagar_parcelas(compra: Compra) -> None:
    """Apaga as parcelas da compra, devolvendo ao valor inicial da fatura o que foi separado dele."""
    for parcela in compra.parcelas.filter(separado_do_saldo_centavos__gt=0):
        Fatura.objects.filter(pk=parcela.fatura_id).update(
            saldo_inicial_centavos=F("saldo_inicial_centavos") + parcela.separado_do_saldo_centavos
        )
    compra.parcelas.all().delete()


def _gravar_compra(cartao: Cartao, item) -> CompraRegistrada:
    linha = cartao.linha
    parcelas = gerar_parcelas(linha, item.data_compra, item.valor_centavos, item.parcelas)
    duvida = enquadrar_compra(linha, item.data_compra).duvida_fechamento

    primeira_fatura = obter_fatura(cartao, parcelas[0].ciclo)
    total_antes = primeira_fatura.total_centavos()

    compra = Compra(
        cartao=cartao,
        descricao=item.descricao,
        valor_total_centavos=item.valor_centavos,
        quantidade_parcelas=item.parcelas,
        data_compra=item.data_compra,
        categoria=item.categoria.nome,
        subcategoria=item.categoria.subcategoria or "",
        duvida_fechamento=duvida,
    )
    compra.full_clean()
    compra.save()
    Parcela.objects.bulk_create([
        Parcela(
            compra=compra,
            fatura=primeira_fatura if p.numero == 1 else obter_fatura(cartao, p.ciclo),
            numero=p.numero,
            valor_centavos=p.valor_centavos,
        )
        for p in parcelas
    ])
    return CompraRegistrada(
        compra=compra,
        fatura=primeira_fatura,
        valor_nesta_fatura=parcelas[0].valor_centavos,
        total_fatura_antes=total_antes,
        total_fatura_depois=primeira_fatura.total_centavos(),
        comprometido_futuro=sum(p.valor_centavos for p in parcelas[1:]),
    )
