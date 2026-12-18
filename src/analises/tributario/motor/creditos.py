"""
Crédito tributário sobre as compras do período.

Fica fora de apuracao.py pelo mesmo motivo de encargos.py: lá tudo é
calculado sobre uma base unitária de R$ 1,00 de venda e escalado. O
crédito é um valor de período, vindo das compras, que não guarda relação
fixa com a venda do mesmo período — comprou-se mais ou menos estoque.

Duas aproximações assumidas, e ambas aparecem na tela:

1. A base é informada como "compras com direito a crédito", não como
   total de compras: cesta básica com alíquota zero, monofásicos e
   fornecedor do Simples não geram crédito cheio.

2. A alíquota usada é a do próprio regime. O crédito real é o destacado
   na nota do fornecedor, que varia pelo estado de origem e pelo
   produto. Serve para dimensionar caixa, não para apurar tributo.
"""

from decimal import Decimal
from typing import Tuple

from src.analises.tributario.modelos import CreditoApurado, Regime

ZERO = Decimal("0")


def apurar_creditos(
    regime: Regime, base_compras: Decimal
) -> Tuple[CreditoApurado, ...]:
    """
    Crédito de cada tributo do regime que admite não cumulatividade.

    Tributo desligado não entra: se o operador tirou o PIS da simulação,
    não faz sentido creditar PIS.
    """
    if not isinstance(base_compras, Decimal):
        raise TypeError(
            "A base de compras precisa ser Decimal. Converta com "
            "Decimal(str(valor)) para não herdar o erro do float."
        )

    if base_compras < ZERO:
        raise ValueError("A base de compras não pode ser negativa.")

    return tuple(
        CreditoApurado(
            codigo=tributo.codigo,
            nome=tributo.nome,
            base_valor=base_compras,
            aliquota=tributo.aliquota,
            valor=base_compras * tributo.aliquota,
        )
        for tributo in regime.ativos
        if tributo.gera_credito
    )


def total_dos_creditos(creditos: Tuple[CreditoApurado, ...]) -> Decimal:
    """Soma dos créditos a abater do débito da venda."""
    return sum((c.valor for c in creditos), ZERO)