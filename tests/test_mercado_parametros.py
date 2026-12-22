"""
Testes do leitor do mercado.yaml e do cache de séries.

Os dicionários são montados no próprio teste; um único caso toca o
arquivo de verdade, para pegar erro de indentação e campo faltando antes
de o app subir — o mesmo papel do teste equivalente do tax_rates.yaml.
"""

from datetime import datetime, timedelta, timezone

import pytest

from src.analises.mercado.cache import CacheDeSeries
from src.analises.mercado.parametros import (
    carregar_parametros,
    montar_parametros,
)
from src.analises.mercado.series import Serie

INDICADOR_VALIDO = {
    "codigo": "selic",
    "nome": "Selic",
    "fonte": "Banco Central (SGS)",
    "codigo_sgs": 1178,
    "unidade": "% ao ano",
    "periodicidade": "diaria",
    "cache_horas": 6,
    "ativa": True,
    "conferida_em": "2026-12-22",
}


def montar(indicadores):
    return montar_parametros({"indicadores": indicadores})


def serie_vazia(codigo="selic"):
    return Serie(
        codigo=codigo,
        nome="Teste",
        unidade="% ao ano",
        fonte="Teste",
        periodicidade="diaria",
        pontos=(),
        consultada_em=datetime.now(timezone.utc),
    )


# ------------------------------------------------------------------
# Leitura e validação
# ------------------------------------------------------------------
def test_le_um_indicador():
    parametros = montar([INDICADOR_VALIDO])
    (indicador,) = parametros.indicadores

    assert indicador.codigo == "selic"
    assert indicador.codigo_sgs == 1178
    assert indicador.ativa is True


def test_ativos_filtra_os_desligados():
    desligado = {**INDICADOR_VALIDO, "codigo": "cdi", "ativa": False}
    parametros = montar([INDICADOR_VALIDO, desligado])

    assert [i.codigo for i in parametros.ativos] == ["selic"]


def test_ativo_sem_codigo_sgs_e_recusado():
    """
    A trava que dá nome a esta etapa: série ligada sem código conferido
    traria dado errado com cara de certo.
    """
    sem_codigo = {**INDICADOR_VALIDO, "codigo_sgs": None}

    with pytest.raises(ValueError, match="não tem codigo_sgs"):
        montar([sem_codigo])


def test_ativo_sem_data_de_conferencia_e_recusado():
    sem_data = {**INDICADOR_VALIDO, "conferida_em": None}

    with pytest.raises(ValueError, match="conferida_em"):
        montar([sem_data])


def test_desligado_pode_ficar_incompleto():
    """
    Indicador desligado é rascunho: pode estar sem código enquanto
    espera conferência.
    """
    rascunho = {
        **INDICADOR_VALIDO,
        "ativa": False,
        "codigo_sgs": None,
        "conferida_em": None,
    }

    parametros = montar([rascunho])
    assert parametros.ativos == ()


def test_periodicidade_invalida_e_recusada():
    invalido = {**INDICADOR_VALIDO, "periodicidade": "semanal"}

    with pytest.raises(ValueError, match="periodicidade"):
        montar([invalido])


def test_cache_horas_zero_e_recusado():
    invalido = {**INDICADOR_VALIDO, "cache_horas": 0}

    with pytest.raises(ValueError, match="cache_horas"):
        montar([invalido])


def test_codigo_repetido_e_recusado():
    """Dois indicadores com o mesmo código tornam a busca ambígua."""
    with pytest.raises(ValueError, match="repetidos"):
        montar([INDICADOR_VALIDO, dict(INDICADOR_VALIDO)])


@pytest.mark.parametrize(
    "campo", ["codigo", "nome", "fonte", "unidade", "periodicidade"]
)
def test_campo_obrigatorio_ausente_e_recusado(campo):
    incompleto = dict(INDICADOR_VALIDO)
    del incompleto[campo]

    with pytest.raises(ValueError, match=f"'{campo}'"):
        montar([incompleto])


def test_indicador_inexistente_informa_os_disponiveis():
    parametros = montar([INDICADOR_VALIDO])

    with pytest.raises(KeyError, match="Disponíveis"):
        parametros.indicador("ipca")


def test_arquivo_do_projeto_carrega_com_os_juros():
    """
    Único teste que toca o arquivo de verdade. Confere que as três
    séries de juros estão declaradas e ativas — sem fixar o número da
    série, porque isso é parâmetro e pode mudar.
    """
    parametros = carregar_parametros()
    codigos = {i.codigo for i in parametros.ativos}

    assert {"selic_meta", "selic", "cdi"} <= codigos


# ------------------------------------------------------------------
# Cache
# ------------------------------------------------------------------
def test_cache_vazio_nao_tem_entrada():
    cache = CacheDeSeries()

    assert cache.obter("selic") is None
    assert cache.esta_fresca("selic", horas=6) is False


def test_guarda_e_recupera():
    cache = CacheDeSeries()
    cache.guardar("selic", serie_vazia())

    assert cache.obter("selic").serie.codigo == "selic"
    assert cache.esta_fresca("selic", horas=6) is True


def test_entrada_vencida_continua_disponivel():
    """
    O ponto deste cache: vencer não é descartar. A série antiga precisa
    sobreviver para servir de último valor conhecido quando a API falhar.
    """
    cache = CacheDeSeries()
    ontem = datetime.now(timezone.utc) - timedelta(hours=30)
    cache.guardar("selic", serie_vazia(), agora=ontem)

    assert cache.esta_fresca("selic", horas=6) is False
    assert cache.obter("selic") is not None


def test_guardar_de_novo_renova_a_frescura():
    cache = CacheDeSeries()
    antigo = datetime.now(timezone.utc) - timedelta(hours=30)
    cache.guardar("selic", serie_vazia(), agora=antigo)
    cache.guardar("selic", serie_vazia())

    assert cache.esta_fresca("selic", horas=6) is True


def test_limpar_esvazia():
    cache = CacheDeSeries()
    cache.guardar("selic", serie_vazia())
    cache.limpar()

    assert cache.obter("selic") is None