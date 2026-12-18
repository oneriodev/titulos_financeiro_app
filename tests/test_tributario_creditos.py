"""
Testes do crédito tributário e do seu efeito na consolidação.

Números redondos de propósito. Regime de teste: ICMS 10% que gera
crédito e ICMS-ST 5% que não gera — assim dá para ver que só o primeiro
entra no crédito.
"""

from dataclasses import replace
from decimal import Decimal

import pytest

from src.analises.tributario.modelos import (
    MODO_POR_DENTRO,
    Opcoes,
    Regime,
    Tributo,
)
from src.analises.tributario.motor.apuracao import apurar_de_preco_bruto
from src.analises.tributario.motor.consolidacao import consolidar
from src.analises.tributario.motor.creditos import (
    apurar_creditos,
    total_dos_creditos,
)


@pytest.fixture
def regime():
    """ICMS 10% com crédito e ICMS-ST 5% sem crédito."""
    return Regime(
        codigo="teste",
        nome="Teste",
        tributos=(
            Tributo(
                codigo="icms",
                nome="ICMS",
                aliquota=Decimal("0.10"),
                modo=MODO_POR_DENTRO,
                gera_credito=True,
            ),
            Tributo(
                codigo="icms_st",
                nome="ICMS-ST",
                aliquota=Decimal("0.05"),
                modo=MODO_POR_DENTRO,
                gera_credito=False,
            ),
        ),
    )


@pytest.fixture
def venda(regime):
    """100.000 de venda: 10.000 de ICMS e 5.000 de ST = 15.000."""
    return apurar_de_preco_bruto(Decimal("100000"), regime, Opcoes())


def test_so_credita_quem_declara_gera_credito(regime):
    creditos = apurar_creditos(regime, Decimal("50000"))
    assert [c.codigo for c in creditos] == ["icms"]


def test_credito_e_base_vezes_aliquota(regime):
    creditos = apurar_creditos(regime, Decimal("50000"))
    assert creditos[0].valor == Decimal("5000.00")
    assert total_dos_creditos(creditos) == Decimal("5000.00")


def test_tributo_desligado_nao_credita(regime):
    """Tirar o ICMS da simulação não pode continuar creditando ICMS."""
    desligado = Regime(
        codigo=regime.codigo,
        nome=regime.nome,
        tributos=(
            replace(regime.tributos[0], ativo=False),
            regime.tributos[1],
        ),
    )
    assert apurar_creditos(desligado, Decimal("50000")) == ()


def test_sem_compras_nao_ha_credito(regime):
    creditos = apurar_creditos(regime, Decimal("0"))
    assert total_dos_creditos(creditos) == Decimal("0")


def test_base_negativa_e_recusada(regime):
    with pytest.raises(ValueError, match="não pode ser negativa"):
        apurar_creditos(regime, Decimal("-1"))


def test_base_float_e_recusada(regime):
    with pytest.raises(TypeError, match="Decimal"):
        apurar_creditos(regime, 50000.0)


def test_saldo_a_recolher_desconta_o_credito(regime, venda):
    """Débito 15.000 menos crédito 5.000 = 10.000 a recolher."""
    creditos = apurar_creditos(regime, Decimal("50000"))
    impacto = consolidar(venda, creditos=creditos)

    assert impacto.total_venda == Decimal("15000.0000")
    assert impacto.total_creditos == Decimal("5000.00")
    assert impacto.saldo_venda_a_recolher == Decimal("10000.0000")
    assert impacto.saldo_credor == Decimal("0")


def test_credito_maior_que_debito_nao_vira_imposto_negativo(regime, venda):
    """
    Comprou-se 200.000 e vendeu-se 100.000: crédito de 20.000 contra
    débito de 15.000. O desembolso é zero e sobram 5.000 de saldo credor
    para o período seguinte — não é dinheiro de volta.
    """
    creditos = apurar_creditos(regime, Decimal("200000"))
    impacto = consolidar(venda, creditos=creditos)

    assert impacto.saldo_venda_a_recolher == Decimal("0")
    assert impacto.saldo_credor == Decimal("5000.0000")
    assert impacto.total_geral == Decimal("0")


def test_total_bruto_ignora_o_credito(regime, venda):
    """
    O bruto serve para mostrar quanto o crédito economizou: 15.000 de
    débito contra 10.000 de desembolso.
    """
    creditos = apurar_creditos(regime, Decimal("50000"))
    impacto = consolidar(venda, creditos=creditos)

    assert impacto.total_bruto == Decimal("15000.0000")
    assert impacto.total_geral == Decimal("10000.0000")


def test_peso_usa_o_desembolso_e_nao_o_debito(regime, venda):
    """10.000 / 100.000 = 10%, e não os 15% do débito cheio."""
    creditos = apurar_creditos(regime, Decimal("50000"))
    impacto = consolidar(venda, creditos=creditos)

    assert impacto.peso_sobre_faturamento == Decimal("0.10")
    assert impacto.venda.carga_efetiva == Decimal("0.15")


def test_composicao_usa_o_saldo_e_nao_o_debito(regime, venda):
    creditos = apurar_creditos(regime, Decimal("50000"))
    impacto = consolidar(venda, creditos=creditos)

    assert impacto.totais_por_base["venda"] == Decimal("10000.0000")


def test_sem_credito_o_comportamento_antigo_se_mantem(venda):
    """
    Garante que acrescentar crédito não mudou o resultado de quem não
    informa compras — é a trava de que os números de ontem continuam.
    """
    impacto = consolidar(venda)

    assert impacto.total_creditos == Decimal("0")
    assert impacto.saldo_venda_a_recolher == impacto.total_venda
    assert impacto.total_geral == impacto.total_bruto
    assert impacto.peso_sobre_faturamento == venda.carga_efetiva