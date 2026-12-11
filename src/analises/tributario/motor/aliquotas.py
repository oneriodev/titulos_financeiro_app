"""
Conversão entre alíquotas por dentro e por fora.

Existe um módulo só para isso porque essa conversão é a única forma
honesta de comparar o regime atual com a Reforma: 26,5% por fora não é
"mais caro" que 26,25% por dentro, apesar de o número ser maior. Sem
converter, a comparação engana.
"""

from decimal import Decimal

UM = Decimal("1")


def por_fora_para_por_dentro(aliquota_fora: Decimal) -> Decimal:
    """
    Converte uma alíquota por fora no equivalente por dentro.

        t_dentro = t_fora / (1 + t_fora)

    Exemplo: 26,5% por fora equivalem a 20,9486...% por dentro, porque o
    imposto de R$ 26,50 está contido num preço final de R$ 126,50.
    """
    _validar(aliquota_fora, "por fora")
    return aliquota_fora / (UM + aliquota_fora)


def por_dentro_para_por_fora(aliquota_dentro: Decimal) -> Decimal:
    """
    Converte uma alíquota por dentro no equivalente por fora.

        t_fora = t_dentro / (1 - t_dentro)

    Exemplo: 20% por dentro equivalem a 25% por fora, porque o imposto de
    R$ 20,00 contido em R$ 100,00 é o mesmo que R$ 20,00 somados a
    R$ 80,00 de valor líquido.
    """
    _validar(aliquota_dentro, "por dentro")

    if aliquota_dentro >= UM:
        raise ValueError(
            "Uma alíquota por dentro de 100% ou mais não tem equivalente "
            "por fora: não sobraria valor líquido para servir de base."
        )

    return aliquota_dentro / (UM - aliquota_dentro)


def _validar(aliquota: Decimal, rotulo: str) -> None:
    if not isinstance(aliquota, Decimal):
        raise TypeError(
            f"A alíquota {rotulo} precisa ser Decimal para não herdar o "
            "erro de arredondamento do float."
        )

    if aliquota < 0:
        raise ValueError(f"Alíquota {rotulo} negativa não faz sentido.")