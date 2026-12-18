"""
Testes da consolidação venda + encargos.

Os números são redondos de propósito: faturamento 100.000 com carga de
26,25% dá 26.250 de tributo sobre a venda, e a folha de 50.000 a 20% dá
10.000. Dá para conferir tudo de cabeça.
"""

from decimal import Decimal

import pytest

from src.analises.tributario.modelos import (
    BASE_FOLHA,
    BASE_RESULTADO,
    MODO_POR_DENTRO,
    Opcoes,
    TributoSobreBase,
    regime_aliquota_unica,
)
from src.analises.tributario.motor.apuracao import apurar_de_preco_bruto
from src.analises.tributario.motor.consolidacao import consolidar
from src.analises.tributario.motor.encargos import apurar_encargos


@pytest.fixture
def venda():
    """100.000 com carga de 26,25% por dentro: 26.250 de tributo."""
    regime = regime_aliquota_unica(Decimal("0.2625"), modo=MODO_POR_DENTRO)
    return apurar_de_preco_bruto(Decimal("100000"), regime, Opcoes())


@pytest.fixture
def encargos():
    """Folha de 50.000 a 20% e lucro de 10.000 a 9%."""
    tributos = (
        TributoSobreBase(
            codigo="inss",
            nome="INSS",
            base=BASE_FOLHA,
            aliquota=Decimal("0.20"),
        ),
        TributoSobreBase(
            codigo="csll",
            nome="CSLL",
            base=BASE_RESULTADO,
            aliquota=Decimal("0.09"),
        ),
    )
    return apurar_encargos(
        tributos,
        {BASE_FOLHA: Decimal("50000"), BASE_RESULTADO: Decimal("10000")},
    )


def test_sem_encargos_o_total_e_so_a_venda(venda):
    impacto = consolidar(venda)
    assert impacto.total_encargos == Decimal("0")
    assert impacto.total_geral == Decimal("26250.0000")


def test_sem_encargos_o_peso_coincide_com_a_carga(venda):
    """
    É o estado da tela antes de o operador informar folha e lucro: os
    dois indicadores dizem a mesma coisa, e não há risco de confusão.
    """
    impacto = consolidar(venda)
    assert impacto.peso_sobre_faturamento == venda.carga_efetiva


def test_total_geral_soma_as_tres_familias(venda, encargos):
    """26.250 da venda + 10.000 da folha + 900 do lucro = 37.150."""
    impacto = consolidar(venda, encargos)
    assert impacto.total_venda == Decimal("26250.0000")
    assert impacto.total_encargos == Decimal("10900.00")
    assert impacto.total_geral == Decimal("37150.0000")


def test_peso_sobre_faturamento_nao_e_a_carga_da_venda(venda, encargos):
    """
    O ponto da nomenclatura: 37.150 / 100.000 = 37,15%, bem acima dos
    26,25% da venda. São números diferentes porque respondem perguntas
    diferentes — e por isso têm nomes diferentes.
    """
    impacto = consolidar(venda, encargos)
    assert impacto.peso_sobre_faturamento == Decimal("0.3715")
    assert impacto.venda.carga_efetiva == Decimal("0.2625")


def test_faturamento_zero_nao_divide_por_zero(encargos):
    """Simular só a folha, sem venda, é uso legítimo."""
    regime = regime_aliquota_unica(Decimal("0.2625"), modo=MODO_POR_DENTRO)
    sem_venda = apurar_de_preco_bruto(Decimal("0"), regime, Opcoes())

    impacto = consolidar(sem_venda, encargos)
    assert impacto.peso_sobre_faturamento == Decimal("0")
    assert impacto.total_geral == Decimal("10900.00")


def test_totais_por_base_agrupa_por_familia(venda, encargos):
    impacto = consolidar(venda, encargos)
    totais = impacto.totais_por_base

    assert totais["venda"] == Decimal("26250.0000")
    assert totais[BASE_FOLHA] == Decimal("10000.00")
    assert totais[BASE_RESULTADO] == Decimal("900.00")


def test_totais_por_base_soma_tributos_da_mesma_familia(venda):
    """Dois tributos sobre a folha aparecem somados numa linha só."""
    tributos = (
        TributoSobreBase(
            codigo="inss",
            nome="INSS",
            base=BASE_FOLHA,
            aliquota=Decimal("0.20"),
        ),
        TributoSobreBase(
            codigo="fgts",
            nome="FGTS",
            base=BASE_FOLHA,
            aliquota=Decimal("0.08"),
        ),
    )
    apurados = apurar_encargos(tributos, {BASE_FOLHA: Decimal("50000")})

    impacto = consolidar(venda, apurados)
    assert impacto.totais_por_base[BASE_FOLHA] == Decimal("14000.00")


def test_venda_permanece_acessivel_inteira(venda, encargos):
    """
    A tela precisa da cascata da venda ao lado do consolidado, sem
    recalcular.
    """
    impacto = consolidar(venda, encargos)
    assert impacto.venda.tributos == venda.tributos
    assert impacto.venda.receita_liquida == venda.receita_liquida