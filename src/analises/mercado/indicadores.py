"""
Cálculos sobre uma série de mercado.

O documento limita o tratamento estatístico desta aba a uma coisa só:
"valor atual × média dos últimos 12 meses", sem classificar como bom ou
ruim. Este módulo faz exatamente isso e nada além.

A diferença entre o atual e a média sai em PONTOS da unidade da série,
não em porcentagem. Selic que vai de 10% para 12% subiu 2 pontos; dizer
"subiu 20%" seria outra informação, e a confusão entre as duas é
clássica em relatório financeiro.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Tuple

from src.analises.mercado.series import PontoSerie, Serie

MESES_DA_JANELA = 12


@dataclass(frozen=True)
class ResumoIndicador:
    """
    O retrato de uma série: onde está e como se compara ao próprio
    passado recente.
    """

    atual: Decimal
    referencia: date
    media_do_periodo: Decimal
    diferenca_em_pontos: Decimal
    quantidade_de_pontos: int


def _inicio_da_janela(fim: date, meses: int) -> date:
    """
    A data de corte da janela, contada para trás a partir da referência.

    Trabalha em meses, e não em número de pontos, porque a mesma função
    serve para série diária e mensal: 12 pontos de uma série diária
    seriam doze dias, não doze meses.
    """
    ano = fim.year
    mes = fim.month - meses

    while mes <= 0:
        mes += 12
        ano -= 1

    # Usa o dia 1 para não tropeçar em 31 de janeiro menos um mês.
    return date(ano, mes, 1)


def pontos_da_janela(
    serie: Serie, meses: int = MESES_DA_JANELA
) -> Tuple[PontoSerie, ...]:
    """Pontos dentro dos últimos N meses, contados do ponto mais recente."""
    ultimo = serie.ultimo
    if ultimo is None:
        return ()

    corte = _inicio_da_janela(ultimo.data, meses)
    return tuple(p for p in serie.pontos if p.data >= corte)


def resumir(
    serie: Serie, meses: int = MESES_DA_JANELA
) -> ResumoIndicador | None:
    """
    Resume a série, ou devolve None se não houver dado.

    None em vez de um resumo zerado: zero é valor legítimo de taxa, e a
    tela precisa distinguir "não há dado" de "a taxa é zero".
    """
    ultimo = serie.ultimo
    if ultimo is None:
        return None

    janela = pontos_da_janela(serie, meses)
    soma = sum((p.valor for p in janela), Decimal("0"))
    media = soma / len(janela)

    return ResumoIndicador(
        atual=ultimo.valor,
        referencia=ultimo.data,
        media_do_periodo=media,
        diferenca_em_pontos=ultimo.valor - media,
        quantidade_de_pontos=len(janela),
    )