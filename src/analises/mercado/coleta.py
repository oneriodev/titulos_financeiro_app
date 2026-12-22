"""
Decide entre reaproveitar o cache e consultar a fonte.

Módulo puro: recebe o buscador como parâmetro em vez de importar o
cliente do SGS. Isso tem dois efeitos — o teste injeta um buscador falso
e roda sem rede, e o dia em que o IBGE entrar (etapas M2 e M3) a mesma
função serve, porque ela não sabe de qual fonte a série veio.

A regra que dá sentido ao módulo: série vencida não é série inútil. Se a
API falhar, o valor antigo vale mais que tela vazia — desde que a tela
diga que é antigo. Mostrar dado velho sem avisar seria pior que não
mostrar nada.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Optional

from src.analises.mercado.cache import CacheDeSeries
from src.analises.mercado.parametros import IndicadorConfig
from src.analises.mercado.series import ErroDeFonte, Serie

# De onde veio a série que a tela vai mostrar.
ORIGEM_CACHE = "cache"
ORIGEM_FONTE = "fonte"
ORIGEM_CACHE_VENCIDO = "cache_vencido"


@dataclass(frozen=True)
class ResultadoColeta:
    """
    O que a tela recebe: a série, de onde veio e o que deu errado.

    Série e erro podem coexistir: é o caso do cache vencido com a API
    fora do ar — há o que mostrar e há o que avisar.
    """

    serie: Optional[Serie]
    origem: str
    guardada_em: Optional[datetime] = None
    erro: str = ""

    @property
    def tem_dado(self) -> bool:
        return self.serie is not None

    @property
    def esta_desatualizada(self) -> bool:
        return self.origem == ORIGEM_CACHE_VENCIDO


def obter_serie(
    config: IndicadorConfig,
    cache: CacheDeSeries,
    buscador: Callable[[IndicadorConfig], Serie],
    agora: Optional[datetime] = None,
) -> ResultadoColeta:
    """
    Devolve a série do indicador, do cache ou da fonte.

    O buscador recebe a configuração e devolve a série, ou levanta
    ErroDeFonte. Quem o monta é a aba, amarrando o cliente certo para
    cada fonte.
    """
    agora = agora or datetime.now(timezone.utc)

    if cache.esta_fresca(config.codigo, config.cache_horas, agora):
        entrada = cache.obter(config.codigo)
        return ResultadoColeta(
            serie=entrada.serie,
            origem=ORIGEM_CACHE,
            guardada_em=entrada.guardada_em,
        )

    try:
        serie = buscador(config)
    except ErroDeFonte as erro:
        guardada = cache.obter(config.codigo)

        if guardada is None:
            # Nada em cache e a fonte fora do ar: não há o que mostrar.
            return ResultadoColeta(
                serie=None, origem=ORIGEM_FONTE, erro=str(erro)
            )

        # Vencida, mas é o que existe. A tela avisa que é antiga.
        return ResultadoColeta(
            serie=guardada.serie,
            origem=ORIGEM_CACHE_VENCIDO,
            guardada_em=guardada.guardada_em,
            erro=str(erro),
        )

    cache.guardar(config.codigo, serie, agora)

    return ResultadoColeta(
        serie=serie, origem=ORIGEM_FONTE, guardada_em=agora
    )