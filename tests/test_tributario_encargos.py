"""
Testes dos tributos fora da base da venda.

As alíquotas aqui são inventadas para o teste, e redondas de propósito,
para a conta ser conferível de cabeça. Não são parâmetros do app.
"""

from decimal import Decimal

import pytest

from src.analises.tributario.modelos import (
    BASE_FOLHA,
    BASE_RESULTADO,
    TributoSobreBase,
)
from src.analises.tributario.motor.encargos import (
    apurar_encargo,
    apurar_encargos,
    total_dos_encargos,
)


@pytest.fixture
def inss():
    return TributoSobreBase(
        codigo="inss_patronal",
        nome="INSS patronal",
        base=BASE_FOLHA,
        aliquota=Decimal("0.20"),
    )


@pytest.fixture
def irpj():
    """
    Com adicional: 15% sobre a base e mais 10% sobre o que passa de
    20.000 no período.
    """
    return TributoSobreBase(
        codigo="irpj",
        nome="IRPJ",
        base=BASE_RESULTADO,
        aliquota=Decimal("0.15"),
        adicional_aliquota=Decimal("0.10"),
        adicional_limite=Decimal("20000"),
    )


def test_tributo_simples_e_base_vezes_aliquota(inss):
    apurado = apurar_encargo(inss, Decimal("100000"))
    assert apurado.valor == Decimal("20000.00")
    assert apurado.valor_adicional == Decimal("0")


def test_adicional_incide_so_sobre_o_excedente(irpj):
    """
    Base 50.000: 15% sobre tudo (7.500) mais 10% sobre os 30.000 que
    passam do limite (3.000). Total 10.500 — não 12.500, que sairia se
    o adicional pegasse a base inteira.
    """
    apurado = apurar_encargo(irpj, Decimal("50000"))
    assert apurado.valor_normal == Decimal("7500.00")
    assert apurado.valor_adicional == Decimal("3000.00")
    assert apurado.valor == Decimal("10500.00")


def test_sem_excedente_nao_ha_adicional(irpj):
    apurado = apurar_encargo(irpj, Decimal("20000"))
    assert apurado.valor_adicional == Decimal("0")
    assert apurado.valor == Decimal("3000.00")


def test_base_abaixo_do_limite_nao_gera_adicional_negativo(irpj):
    """O excedente é truncado em zero, nunca vira crédito."""
    apurado = apurar_encargo(irpj, Decimal("5000"))
    assert apurado.valor_adicional == Decimal("0")
    assert apurado.valor == Decimal("750.00")


def test_aliquota_efetiva_sobe_com_o_adicional(irpj):
    apurado = apurar_encargo(irpj, Decimal("50000"))
    assert apurado.aliquota == Decimal("0.15")
    assert apurado.aliquota_efetiva == Decimal("0.21")


def test_base_zero_nao_divide_por_zero(irpj):
    """Mês sem lucro tributável é situação normal, não erro."""
    apurado = apurar_encargo(irpj, Decimal("0"))
    assert apurado.valor == Decimal("0")
    assert apurado.aliquota_efetiva == Decimal("0")


def test_base_negativa_e_recusada(irpj):
    with pytest.raises(ValueError, match="não pode ser negativo"):
        apurar_encargo(irpj, Decimal("-1"))


def test_base_float_e_recusada(inss):
    with pytest.raises(TypeError, match="Decimal"):
        apurar_encargo(inss, 100000.0)


def test_apura_cada_tributo_na_base_da_sua_familia(inss, irpj):
    apurados = apurar_encargos(
        (inss, irpj),
        {BASE_FOLHA: Decimal("100000"), BASE_RESULTADO: Decimal("50000")},
    )
    por_codigo = {a.codigo: a for a in apurados}
    assert por_codigo["inss_patronal"].valor == Decimal("20000.00")
    assert por_codigo["irpj"].valor == Decimal("10500.00")


def test_tributo_desligado_fica_de_fora(inss, irpj):
    from dataclasses import replace

    apurados = apurar_encargos(
        (replace(inss, ativo=False), irpj),
        {BASE_FOLHA: Decimal("100000"), BASE_RESULTADO: Decimal("50000")},
    )
    assert [a.codigo for a in apurados] == ["irpj"]


def test_base_nao_informada_vale_zero(inss, irpj):
    """
    O operador que simula só a folha deixa o lucro em branco. O IRPJ
    aparece com valor zero, em vez de sumir — a tela precisa poder dizer
    que ele existe e ficou sem base.
    """
    apurados = apurar_encargos((inss, irpj), {BASE_FOLHA: Decimal("100000")})
    por_codigo = {a.codigo: a for a in apurados}
    assert por_codigo["irpj"].valor == Decimal("0")
    assert por_codigo["inss_patronal"].valor == Decimal("20000.00")


def test_base_desconhecida_e_recusada(inss):
    with pytest.raises(ValueError, match="desconhecida"):
        apurar_encargos((inss,), {"patrimonio": Decimal("1000")})


def test_total_soma_os_encargos(inss, irpj):
    apurados = apurar_encargos(
        (inss, irpj),
        {BASE_FOLHA: Decimal("100000"), BASE_RESULTADO: Decimal("50000")},
    )
    assert total_dos_encargos(apurados) == Decimal("30500.00")


def test_base_venda_nao_vale_para_esta_familia():
    """
    Tributo da venda tem caminho próprio em apuracao.py; declarar um
    aqui seria duplicar a regra.
    """
    with pytest.raises(ValueError, match="base 'venda' é inválida"):
        TributoSobreBase(
            codigo="icms",
            nome="ICMS",
            base="venda",
            aliquota=Decimal("0.17"),
        )


def test_aliquota_float_e_recusada():
    with pytest.raises(TypeError, match="Decimal"):
        TributoSobreBase(
            codigo="x", nome="X", base=BASE_FOLHA, aliquota=0.2
        )


def test_aliquota_acima_de_cem_por_cento_e_recusada():
    with pytest.raises(ValueError, match="ultrapassaria"):
        TributoSobreBase(
            codigo="x", nome="X", base=BASE_FOLHA, aliquota=Decimal("1.5")
        )