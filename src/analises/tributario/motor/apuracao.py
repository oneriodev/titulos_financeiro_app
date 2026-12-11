"""
Apuração dos tributos de uma venda.

Toda a matemática gira em volta de um único número: a carga efetiva
unitária, que é o imposto contido em R$ 1,00 de preço bruto.

Como todas as bases são lineares no preço, essa fração não depende do
valor da venda. Calculando-a uma vez com preço bruto igual a 1, os dois
sentidos da conta saem dela:

    tenho o preço bruto    -> imposto = bruto x carga
                              líquido = bruto - imposto

    tenho a receita líquida -> bruto = líquido / (1 - carga)

Isso evita duas implementações paralelas que poderiam divergir, e dá de
graça a alíquota equivalente por dentro de um regime por fora: para o
IBS/CBS, a carga efetiva é exatamente esse equivalente.
"""

from decimal import Decimal
from typing import Tuple

from src.analises.tributario.modelos import (
    MODO_POR_DENTRO,
    Opcoes,
    Regime,
    ResultadoVenda,
    TributoApurado,
)

UM = Decimal("1")
ZERO = Decimal("0")

# Instância única para servir de valor padrão nas funções públicas.
# Opcoes é frozen, então compartilhar a mesma instância é seguro e evita
# criar um objeto a cada chamada (e o aviso B008 do Ruff).
OPCOES_PADRAO = Opcoes()


# ---------------------------------------------------------------------
# Núcleo: apuração sobre uma base unitária
# ---------------------------------------------------------------------
def _apurar_unitario(
    regime: Regime, opcoes: Opcoes
) -> Tuple[Tuple[TributoApurado, ...], Decimal]:
    """
    Apura os tributos sobre um preço bruto de R$ 1,00.

    Devolve os tributos apurados e a carga efetiva (imposto por R$ 1,00
    de preço bruto). As duas funções públicas apenas escalam esse
    resultado para o valor real da venda.
    """
    modo = regime.modo  # valida mistura de modos e regime vazio
    ativos = regime.ativos

    if modo == MODO_POR_DENTRO:
        # Por dentro, o imposto está contido no preço: a base é o próprio
        # preço bruto, eventualmente menos o ICMS.
        icms_unitario = sum(
            (t.aliquota for t in ativos if t.compoe_icms), ZERO
        )

        apurados = []
        for tributo in ativos:
            desconta_icms = (
                opcoes.excluir_icms_da_base and tributo.base_pode_excluir_icms
            )
            base = (UM - icms_unitario) if desconta_icms else UM
            apurados.append(
                TributoApurado(
                    codigo=tributo.codigo,
                    nome=tributo.nome,
                    aliquota=tributo.aliquota,
                    modo=tributo.modo,
                    base=base,
                    valor=base * tributo.aliquota,
                )
            )

        carga = sum((a.valor for a in apurados), ZERO)

        if carga >= UM:
            raise ValueError(
                f"Regime '{regime.codigo}': a soma das alíquotas por dentro "
                "consome todo o preço e não deixa receita líquida."
            )

        return tuple(apurados), carga

    # Por fora, o imposto é somado ao valor líquido. Num preço bruto de
    # R$ 1,00, o líquido é 1 / (1 + soma das alíquotas).
    soma = regime.soma_aliquotas
    liquido_unitario = UM / (UM + soma)

    apurados = tuple(
        TributoApurado(
            codigo=t.codigo,
            nome=t.nome,
            aliquota=t.aliquota,
            modo=t.modo,
            base=liquido_unitario,
            valor=liquido_unitario * t.aliquota,
        )
        for t in ativos
    )

    # Equivale a soma / (1 + soma): a alíquota equivalente por dentro.
    carga = liquido_unitario * soma

    return apurados, carga


def carga_efetiva(regime: Regime, opcoes: Opcoes = OPCOES_PADRAO) -> Decimal:
    """
    Imposto contido em cada R$ 1,00 de preço bruto, como fração.

    Para um regime por fora, é também a alíquota equivalente por dentro.
    Útil na tela para comparar regimes sem simular uma venda.
    """
    _, carga = _apurar_unitario(regime, opcoes)
    return carga


# ---------------------------------------------------------------------
# Funções públicas
# ---------------------------------------------------------------------
def apurar_de_preco_bruto(
    preco_bruto: Decimal,
    regime: Regime,
    opcoes: Opcoes = OPCOES_PADRAO,
) -> ResultadoVenda:
    """
    Apura a partir do preço cobrado do consumidor.

    Responde "vendemos R$ X, quanto sobra depois dos impostos?".
    """
    _validar_valor(preco_bruto, "preço bruto")

    unitarios, carga = _apurar_unitario(regime, opcoes)

    tributos = tuple(
        TributoApurado(
            codigo=u.codigo,
            nome=u.nome,
            aliquota=u.aliquota,
            modo=u.modo,
            base=u.base * preco_bruto,
            valor=u.valor * preco_bruto,
        )
        for u in unitarios
    )

    total = sum((t.valor for t in tributos), ZERO)

    return ResultadoVenda(
        regime=regime.codigo,
        preco_bruto=preco_bruto,
        receita_liquida=preco_bruto - total,
        total_tributos=total,
        carga_efetiva=carga,
        tributos=tributos,
    )


def apurar_de_receita_liquida(
    receita_liquida: Decimal,
    regime: Regime,
    opcoes: Opcoes = OPCOES_PADRAO,
) -> ResultadoVenda:
    """
    Apura a partir do valor que a empresa precisa receber.

    Responde "para ficar com R$ X, por quanto preciso vender?". É o
    sentido natural do IBS/CBS, em que o imposto é somado ao líquido.
    """
    _validar_valor(receita_liquida, "receita líquida")

    carga = carga_efetiva(regime, opcoes)
    preco_bruto = receita_liquida / (UM - carga)

    return apurar_de_preco_bruto(preco_bruto, regime, opcoes)


def _validar_valor(valor: Decimal, rotulo: str) -> None:
    if not isinstance(valor, Decimal):
        raise TypeError(
            f"O {rotulo} precisa ser Decimal. Converta com "
            'Decimal(str(valor)) para não herdar o erro do float.'
        )

    if valor < 0:
        raise ValueError(f"O {rotulo} não pode ser negativo.")