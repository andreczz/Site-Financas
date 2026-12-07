"""Operações de cartões e compras.

As telas (etapa 5) só devem gravar dados por estas funções. Todas recebem o
usuário logado e conferem que cada cartão pertence a ele.
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from zoneinfo import ZoneInfo

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from nucleo.ciclos import Ciclo, enquadrar_compra
from nucleo.dinheiro import formatar_brl
from nucleo.interpretador import ErroInterpretacao, interpretar
from nucleo.parcelas import gerar_parcelas

from .models import MAX_CARTOES_POR_USUARIO, Cartao, Compra, Fatura, Parcela, normalizar_apelido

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
    instituicao: str,
    dia_fechamento: int,
    dia_vencimento: int,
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
    cartao = Cartao(
        usuario=usuario,
        apelido=apelido,
        instituicao=instituicao.strip(),
        dia_fechamento=dia_fechamento,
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
        fatura = obter_fatura(cartao, enquadrar_compra(cartao.config, referencia).ciclo)
        fatura.saldo_inicial_centavos = saldo_inicial_centavos
        fatura.saldo_inicial_referencia = referencia
        fatura.full_clean()
        fatura.save()
    return cartao


@transaction.atomic
def definir_cartao_padrao(usuario, cartao: Cartao) -> None:
    _garantir_dono(usuario, cartao)
    Cartao.objects.do_usuario(usuario).filter(padrao=True).exclude(pk=cartao.pk).update(padrao=False)
    Cartao.objects.filter(pk=cartao.pk).update(padrao=True)
    cartao.padrao = True


# ---------- Compras ----------

@dataclass(frozen=True)
class CompraRegistrada:
    compra: Compra
    fatura: Fatura                # fatura da 1ª parcela
    valor_nesta_fatura: int       # 1ª parcela (ou valor total, se à vista)
    total_fatura_antes: int
    total_fatura_depois: int
    comprometido_futuro: int      # soma das parcelas seguintes


@dataclass
class ResultadoRegistro:
    registradas: list[CompraRegistrada] = field(default_factory=list)
    erros: list[ErroInterpretacao] = field(default_factory=list)
    # Compras repetidas na mesma mensagem: nada foi gravado; a tela pede confirmação.
    duplicadas: list[list[str]] = field(default_factory=list)

    @property
    def precisa_confirmar(self) -> bool:
        return bool(self.duplicadas)


def registrar_texto(
    usuario,
    texto: str,
    *,
    cartao_padrao: Cartao | None = None,
    confirmar_duplicadas: bool = False,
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
    padrao = cartao_padrao or next((c for c in cartoes.values() if c.padrao), None)

    with transaction.atomic():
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
            resultado.registradas.append(_gravar_compra(cartao, item))
    return resultado


def _linha_de(item) -> str:
    return f"{item.descricao} {formatar_brl(item.valor_centavos)}"


def _gravar_compra(cartao: Cartao, item) -> CompraRegistrada:
    parcelas = gerar_parcelas(cartao.config, item.data_compra, item.valor_centavos, item.parcelas)
    duvida = enquadrar_compra(cartao.config, item.data_compra).duvida_fechamento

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
