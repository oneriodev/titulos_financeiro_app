"""
Passos da cascata, do faturamento bruto até a receita líquida.

Fica no motor, e não na tela, porque é cálculo: os passos têm de fechar
com o resultado da apuração. Como função pura, isso é verificável em
teste — se a cascata não fechar, o gráfico estaria contando uma história
diferente da dos cartões.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Tuple

from src.analises.tributario.modelos import ResultadoVenda

# Tipos de passo, usados pelo gráfico para decidir se a barra é uma
# âncora (valor absoluto) ou uma variação sobre a anterior.
TIPO_TOTAL = "total"
TIPO_VARIACAO = "variacao"


@dataclass(frozen=True)
class PassoCascata:
    """Um degrau da cascata."""

    rotulo: str
    valor: Decimal
    tipo: str


def montar_cascata(resultado: ResultadoVenda) -> Tuple[PassoCascata, ...]:
    """
    Monta faturamento bruto, cada tributo como dedução, e receita líquida.

    Os tributos entram com valor negativo porque a cascata mostra o que
    sai do faturamento. A ordem segue a do regime, para que a leitura
    acompanhe a tabela de tributos exibida ao lado.
    """
    passos = [
        PassoCascata("Faturamento bruto", resultado.preco_bruto, TIPO_TOTAL)
    ]

    for tributo in resultado.tributos:
        passos.append(
            PassoCascata(tributo.nome, -tributo.valor, TIPO_VARIACAO)
        )

    passos.append(
        PassoCascata("Receita líquida", resultado.receita_liquida, TIPO_TOTAL)
    )

    return tuple(passos)