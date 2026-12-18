"""
Apuração dos tributos que não incidem sobre a venda.

Separado de apuracao.py de propósito. Lá, toda a matemática gira em
volta da carga efetiva unitária, que só funciona porque as bases são
lineares no preço. Folha e lucro não são: a folha não cresce com a venda
do dia, e o lucro tributável não é fração do faturamento.

Aqui a conta é direta — base × alíquota, mais o adicional sobre o que
excede o limite — e é só isso mesmo. Resistir à tentação de unificar os
dois caminhos é o que mantém a carga efetiva da venda com um significado
só.
"""

from decimal import Decimal

from src.analises.tributario.modelos import (
    BASES_FORA_DA_VENDA,
    EncargoApurado,
    TributoSobreBase,
)

ZERO = Decimal("0")


def _validar_base(valor: Decimal, base: str) -> None:
    if not isinstance(valor, Decimal):
        raise TypeError(
            f"O valor da base '{base}' precisa ser Decimal. Converta com "
            "Decimal(str(valor)) para não herdar o erro do float."
        )

    if valor < 0:
        raise ValueError(
            f"O valor da base '{base}' não pode ser negativo. "
            "Prejuízo no período é base zero, não base negativa."
        )


def apurar_encargo(
    tributo: TributoSobreBase, base_valor: Decimal
) -> EncargoApurado:
    """
    Apura um tributo sobre a sua base.

    O adicional incide só sobre a parcela que excede o limite, não sobre
    a base inteira — é assim que funciona o adicional do IRPJ, e aplicar
    sobre o total inflaria o imposto.
    """
    _validar_base(base_valor, tributo.base)

    valor_normal = base_valor * tributo.aliquota

    excedente = base_valor - tributo.adicional_limite
    if excedente < ZERO:
        excedente = ZERO

    valor_adicional = excedente * tributo.adicional_aliquota

    return EncargoApurado(
        codigo=tributo.codigo,
        nome=tributo.nome,
        base=tributo.base,
        base_valor=base_valor,
        aliquota=tributo.aliquota,
        valor_normal=valor_normal,
        valor_adicional=valor_adicional,
        observacao=tributo.observacao,
    )


def apurar_encargos(
    tributos: tuple[TributoSobreBase, ...],
    bases: dict[str, Decimal],
) -> tuple[EncargoApurado, ...]:
    """
    Apura todos os tributos ativos, cada um sobre a base da sua família.

    Base não informada é tratada como zero, e não como erro: é o caso
    normal do operador que quer simular só a folha e deixa o lucro em
    branco. O resultado traz o tributo com valor zero, para a tela poder
    mostrar que ele existe e não foi calculado por falta de base.
    """
    desconhecidas = sorted(set(bases) - set(BASES_FORA_DA_VENDA))
    if desconhecidas:
        validas = ", ".join(BASES_FORA_DA_VENDA)
        raise ValueError(
            f"Base(s) desconhecida(s): {', '.join(desconhecidas)}. "
            f"Use uma de: {validas}."
        )

    return tuple(
        apurar_encargo(tributo, bases.get(tributo.base, ZERO))
        for tributo in tributos
        if tributo.ativo
    )


def total_dos_encargos(encargos: tuple[EncargoApurado, ...]) -> Decimal:
    """Soma do que sai do caixa fora da tributação da venda."""
    return sum((e.valor for e in encargos), ZERO)