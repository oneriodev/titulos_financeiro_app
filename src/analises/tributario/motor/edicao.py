"""
Edição de um regime com os valores informados na tela.

Existe para que a tela não monte objetos Tributo por conta própria. A
interface só coleta o que o operador digitou e entrega aqui; esta função
devolve um Regime novo, já validado.

Nada é gravado: o tax_rates.yaml continua sendo o ponto de partida, e a
edição vale apenas para a simulação em curso.
"""

from dataclasses import replace
from decimal import Decimal
from typing import Dict, Optional

from src.analises.tributario.modelos import Regime


def aplicar_edicao(
    regime: Regime,
    aliquotas: Optional[Dict[str, Decimal]] = None,
    ativos: Optional[Dict[str, bool]] = None,
) -> Regime:
    """
    Devolve um regime novo com as alíquotas e os liga/desliga informados.

    Tributos não citados nos dicionários mantêm o que vinha do regime
    original, o que permite a tela enviar só o que mudou.

    Um código desconhecido levanta erro em vez de ser ignorado: ignorar
    esconderia um erro de digitação e o operador veria o resultado da
    alíquota antiga pensando que editou a nova.

    Como Tributo é frozen, o replace reexecuta __post_init__ e revalida
    cada alíquota — uma alíquota por dentro de 150% digitada na tela é
    recusada aqui, antes de chegar ao cálculo.
    """
    aliquotas = aliquotas or {}
    ativos = ativos or {}

    codigos = {tributo.codigo for tributo in regime.tributos}
    desconhecidos = sorted((set(aliquotas) | set(ativos)) - codigos)

    if desconhecidos:
        raise ValueError(
            f"Regime '{regime.codigo}' não tem o(s) tributo(s): "
            f"{', '.join(desconhecidos)}."
        )

    novos = tuple(
        replace(
            tributo,
            aliquota=aliquotas.get(tributo.codigo, tributo.aliquota),
            ativo=ativos.get(tributo.codigo, tributo.ativo),
        )
        for tributo in regime.tributos
    )

    return replace(regime, tributos=novos)