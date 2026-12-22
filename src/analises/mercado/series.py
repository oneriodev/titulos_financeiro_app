"""
Formato padrão das séries de mercado.

Toda fonte — Banco Central, IBGE — devolve o seu JSON do seu jeito.
Este módulo define o formato único que o resto do app enxerga, no mesmo
espírito do objeto Layout: a diferença entre as fontes morre na borda,
e indicadores e telas trabalham sobre uma estrutura só.

Os valores são Decimal, não float. Parece exagero para um percentual de
tela, mas a etapa de cruzamento prevê multiplicar essas taxas por
dinheiro (custo do float tributário), e converter depois seria
introduzir float justamente onde o projeto o evita.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Tuple

PERIODICIDADE_DIARIA = "diaria"
PERIODICIDADE_MENSAL = "mensal"
PERIODICIDADE_TRIMESTRAL = "trimestral"

PERIODICIDADES = (
    PERIODICIDADE_DIARIA,
    PERIODICIDADE_MENSAL,
    PERIODICIDADE_TRIMESTRAL,
)


class ErroDeFonte(Exception):
    """
    Falha ao obter ou interpretar a resposta de uma fonte pública.

    Existe como exceção própria para a tela poder tratar "a API não
    respondeu" de modo diferente de um erro de programação. A mensagem
    nomeia a série e o tipo de falha, nunca a URL completa nem o corpo
    da resposta: a regra do projeto é que erro na tela não exponha
    endereço nem conteúdo de terceiros.
    """


@dataclass(frozen=True)
class PontoSerie:
    """Um valor datado."""

    data: date
    valor: Decimal


@dataclass(frozen=True)
class Serie:
    """
    Uma série pronta para a tela, com a procedência junto.

    Guarda fonte, unidade, periodicidade e a data da consulta porque a
    aba precisa mostrar as quatro coisas: um painel de mercado que não
    diz de onde veio nem de quando é o número convida a confiar demais.
    """

    codigo: str
    nome: str
    unidade: str
    fonte: str
    periodicidade: str
    pontos: Tuple[PontoSerie, ...]
    consultada_em: datetime

    def __post_init__(self) -> None:
        if self.periodicidade not in PERIODICIDADES:
            validas = ", ".join(PERIODICIDADES)
            raise ValueError(
                f"Série '{self.codigo}': periodicidade "
                f"'{self.periodicidade}' é inválida. Use: {validas}."
            )

    @property
    def vazia(self) -> bool:
        return not self.pontos

    @property
    def ultimo(self) -> PontoSerie | None:
        """
        O ponto mais recente, ou None se a série veio vazia.

        None em vez de erro: série vazia é resposta legítima de uma API
        pública (feriado, mês ainda não divulgado), e a tela precisa
        distinguir isso de falha.
        """
        if not self.pontos:
            return None
        return max(self.pontos, key=lambda p: p.data)


def para_decimal(valor, contexto: str) -> Decimal:
    """
    Converte um valor da API em Decimal.

    O SGS devolve o número como texto ("15.00"), o que é conveniente:
    Decimal(texto) é exato. Mesmo assim passa por str(), para o dia em
    que uma fonte devolver float.
    """
    if isinstance(valor, Decimal):
        return valor

    if isinstance(valor, bool) or valor is None:
        raise ErroDeFonte(f"{contexto}: valor ausente ou inválido.")

    try:
        return Decimal(str(valor).strip())
    except (InvalidOperation, AttributeError) as erro:
        raise ErroDeFonte(
            f"{contexto}: valor não numérico na resposta."
        ) from erro


def ordenar(pontos: Tuple[PontoSerie, ...]) -> Tuple[PontoSerie, ...]:
    """Do mais antigo para o mais novo, que é a ordem dos gráficos."""
    return tuple(sorted(pontos, key=lambda p: p.data))