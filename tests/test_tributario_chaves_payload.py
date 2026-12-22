"""
Testes da reposição de um cenário salvo nos campos da tela.

Importa o módulo da aba, mas não desenha nada: _chaves_do_payload é uma
função pura que traduz o JSON gravado nas chaves de widget. É o ponto
onde um cenário da versão 1 quebraria, e por isso tem teste.
"""

from decimal import Decimal

import pytest

from src.analises.tributario.modelos import (
    MODO_POR_DENTRO,
    BasesDoPeriodo,
    Opcoes,
    regime_aliquota_unica,
)
from src.analises.tributario.motor.apuracao import apurar_de_preco_bruto
from src.analises.tributario.persistencia.repositorio import montar_payload
from src.analises.tributario.tab_simulador import (
    MODO_UNICA,
    ROTULO_DENTRO,
    _chaves_do_payload,
)


@pytest.fixture
def regime():
    return regime_aliquota_unica(Decimal("0.2625"), modo=MODO_POR_DENTRO)


@pytest.fixture
def resultado(regime):
    return apurar_de_preco_bruto(Decimal("100000"), regime, Opcoes())


def test_repoe_o_faturamento(regime, resultado):
    payload = montar_payload(regime, resultado, Opcoes())
    chaves = _chaves_do_payload(payload)

    assert chaves["tributario_faturamento"] == 100000.0


def test_repoe_o_modo_e_a_carga_da_aliquota_unica(regime, resultado):
    payload = montar_payload(regime, resultado, Opcoes())
    chaves = _chaves_do_payload(payload)

    assert chaves["tributario_modo_entrada"] == MODO_UNICA
    assert chaves["tributario_carga_unica"] == 26.25
    assert chaves["tributario_incidencia_unica"] == ROTULO_DENTRO


def test_repoe_as_bases_do_periodo(regime, resultado):
    periodo = BasesDoPeriodo(
        compras_com_credito=Decimal("60000"),
        folha=Decimal("50000"),
        lucro_tributavel=Decimal("30000"),
    )
    payload = montar_payload(regime, resultado, Opcoes(), periodo)
    chaves = _chaves_do_payload(payload)

    assert chaves["tributario_base_compras"] == 60000.0
    assert chaves["tributario_base_folha"] == 50000.0
    assert chaves["tributario_base_resultado"] == 30000.0


def test_cenario_sem_periodo_nao_cria_as_chaves(regime, resultado):
    """
    Payload da versão 1 não tem a seção. As chaves das bases ficam de
    fora, e os campos da tela mantêm o que já estavam mostrando.
    """
    payload = montar_payload(regime, resultado, Opcoes())
    del payload["periodo"]

    chaves = _chaves_do_payload(payload)

    assert "tributario_base_folha" not in chaves
    assert chaves["tributario_faturamento"] == 100000.0


def test_periodo_zerado_repoe_zero(regime, resultado):
    """
    Zero informado é diferente de não informado: um cenário salvo sem
    folha tem que limpar o campo ao ser reaberto, não manter o valor da
    simulação anterior.
    """
    payload = montar_payload(regime, resultado, Opcoes(), BasesDoPeriodo())
    chaves = _chaves_do_payload(payload)

    assert chaves["tributario_base_folha"] == 0.0


def test_valores_saem_como_float_para_o_widget(regime, resultado):
    """
    O number_input do Streamlit não aceita Decimal. A conversão acontece
    aqui, na borda.
    """
    periodo = BasesDoPeriodo(folha=Decimal("50000"))
    payload = montar_payload(regime, resultado, Opcoes(), periodo)
    chaves = _chaves_do_payload(payload)

    assert isinstance(chaves["tributario_base_folha"], float)