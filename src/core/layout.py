"""
Descrição de um relatório do Consinco.

Cada análise declara um Layout com as regras do seu arquivo. O núcleo
recebe o layout por parâmetro e aplica as regras sem saber de qual
análise se trata.
"""

from dataclasses import dataclass, field

from config.settings import COLUNA_EMPRESA, COLUNA_ESPECIE, COLUNA_PESSOA


@dataclass(frozen=True)
class Layout:
    """Regras de leitura e tratamento de um relatório."""

    nome: str
    renomear: dict[str, str]          # nome no arquivo -> nome padronizado
    datas: list[str]                  # colunas convertidas para data
    valores: dict[str, str]           # chave interna -> coluna monetária
    obrigatorias: list[str]           # sem elas a análise não funciona
    data_referencia: str              # data do filtro de período
    descartadas: list[str] = field(default_factory=list)
    inteiros: list[str] = field(default_factory=lambda: [COLUNA_EMPRESA])
    textos: list[str] = field(
        default_factory=lambda: [COLUNA_PESSOA, COLUNA_ESPECIE]
    )