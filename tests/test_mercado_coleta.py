"""
Testes da decisão entre cache e fonte.

Nenhum toca a rede: o buscador é injetado, e nos testes ele é uma função
que devolve uma série pronta ou levanta ErroDeFonte. São os quatro
ramos da regra, e o terceiro — cache vencido com a fonte fora do ar — é
o que o painel precisa acertar para não ficar em branco quando o Banco
Central estiver instável.
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from src.analises.mercado.cache import CacheDeSeries
from src.analises.mercado.coleta import (
    ORIGEM_CACHE,
    ORIGEM_CACHE_VENCIDO,
    ORIGEM_FONTE,
    obter_serie,
)
from src.analises.mercado.parametros import IndicadorConfig
from src.analises.mercado.series import ErroDeFonte, PontoSerie, Serie

AGORA = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def config():
    return IndicadorConfig(
        codigo="selic",
        nome="Selic",
        fonte="Banco Central (SGS)",
        unidade="% ao ano",
        periodicidade="diaria",
        cache_horas=6,
        ativa=True,
        codigo_sgs=1178,
        conferida_em="2026-12-22",
    )


def serie(valor="13.65"):
    return Serie(
        codigo="selic",
        nome="Selic",
        unidade="% ao ano",
        fonte="Banco Central (SGS)",
        periodicidade="diaria",
        pontos=(PontoSerie(date(2026, 12, 22), Decimal(valor)),),
        consultada_em=AGORA,
    )


def buscador_ok(_config):
    return serie("13.65")


def buscador_quebrado(_config):
    raise ErroDeFonte("Série SGS 1178: falha ao consultar.")


def test_cache_fresco_nao_consulta_a_fonte(config):
    cache = CacheDeSeries()
    cache.guardar("selic", serie("10.00"), agora=AGORA)

    def nao_deveria_ser_chamado(_config):
        raise AssertionError("a fonte não devia ter sido consultada")

    resultado = obter_serie(
        config, cache, nao_deveria_ser_chamado, agora=AGORA
    )

    assert resultado.origem == ORIGEM_CACHE
    assert resultado.serie.pontos[0].valor == Decimal("10.00")


def test_sem_cache_busca_na_fonte(config):
    cache = CacheDeSeries()

    resultado = obter_serie(config, cache, buscador_ok, agora=AGORA)

    assert resultado.origem == ORIGEM_FONTE
    assert resultado.serie.pontos[0].valor == Decimal("13.65")


def test_busca_bem_sucedida_atualiza_o_cache(config):
    cache = CacheDeSeries()
    obter_serie(config, cache, buscador_ok, agora=AGORA)

    assert cache.esta_fresca("selic", horas=6, agora=AGORA) is True


def test_cache_vencido_dispara_nova_busca(config):
    cache = CacheDeSeries()
    cache.guardar("selic", serie("10.00"), agora=AGORA - timedelta(hours=7))

    resultado = obter_serie(config, cache, buscador_ok, agora=AGORA)

    assert resultado.origem == ORIGEM_FONTE
    assert resultado.serie.pontos[0].valor == Decimal("13.65")


def test_cache_vencido_e_fonte_fora_do_ar_usa_o_antigo(config):
    """
    O ramo que dá sentido a este módulo: há dado velho e a API caiu.
    Mostrar o velho é melhor que tela vazia — desde que marcado.
    """
    cache = CacheDeSeries()
    guardado_em = AGORA - timedelta(hours=30)
    cache.guardar("selic", serie("10.00"), agora=guardado_em)

    resultado = obter_serie(
        config, cache, buscador_quebrado, agora=AGORA
    )

    assert resultado.origem == ORIGEM_CACHE_VENCIDO
    assert resultado.esta_desatualizada is True
    assert resultado.serie.pontos[0].valor == Decimal("10.00")
    assert resultado.guardada_em == guardado_em
    assert "falha ao consultar" in resultado.erro


def test_sem_cache_e_fonte_fora_do_ar_nao_tem_dado(config):
    cache = CacheDeSeries()

    resultado = obter_serie(
        config, cache, buscador_quebrado, agora=AGORA
    )

    assert resultado.tem_dado is False
    assert resultado.serie is None
    assert resultado.erro


def test_falha_na_fonte_nao_apaga_o_cache(config):
    """
    Uma consulta malsucedida não pode destruir a rede de segurança.
    """
    cache = CacheDeSeries()
    cache.guardar("selic", serie("10.00"), agora=AGORA - timedelta(hours=30))

    obter_serie(config, cache, buscador_quebrado, agora=AGORA)

    assert cache.obter("selic") is not None