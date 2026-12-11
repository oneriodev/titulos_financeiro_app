"""
Testes das funções puras que a tela do simulador usa.

A tela em si não é testada — é Streamlit. O que precisa de garantia é o
que ela chama: a montagem do regime com as alíquotas editadas e os
passos da cascata, que têm de fechar com o resultado da apuração.
"""

from decimal import Decimal

import pytest

from src.analises.tributario.modelos import (
    MODO_POR_DENTRO,
    MODO_POR_FORA,
    Regime,
    Tributo,
    regime_aliquota_unica,
)
from src.analises.tributario.motor.apuracao import apurar_de_preco_bruto
from src.analises.tributario.motor.arredondamento import arredondar_moeda
from src.analises.tributario.motor.cascata import (
    TIPO_TOTAL,
    TIPO_VARIACAO,
    montar_cascata,
)
from src.analises.tributario.motor.edicao import aplicar_edicao


def _regime() -> Regime:
    return Regime(
        codigo="atual",
        nome="Regime atual",
        tributos=(
            Tributo("icms", "ICMS", Decimal("0.17"), MODO_POR_DENTRO,
                    compoe_icms=True),
            Tributo("pis", "PIS", Decimal("0.0165"), MODO_POR_DENTRO,
                    base_pode_excluir_icms=True),
            Tributo("cofins", "COFINS", Decimal("0.076"), MODO_POR_DENTRO,
                    base_pode_excluir_icms=True),
        ),
    )


# ---------------------------------------------------------------------
# Edição das alíquotas na tela
# ---------------------------------------------------------------------
def test_editar_uma_aliquota_nao_mexe_nas_outras():
    """
    A tela envia só o que mudou; o resto vem do regime original.
    """
    editado = aplicar_edicao(_regime(), aliquotas={"icms": Decimal("0.18")})

    por_codigo = {t.codigo: t for t in editado.tributos}

    assert por_codigo["icms"].aliquota == Decimal("0.18")
    assert por_codigo["pis"].aliquota == Decimal("0.0165")
    assert por_codigo["cofins"].aliquota == Decimal("0.076")


def test_edicao_preserva_os_atributos_de_regra():
    """
    compoe_icms e base_pode_excluir_icms não podem se perder na edição:
    sem eles, a opção de excluir o ICMS da base pararia de funcionar
    depois que o operador mexesse numa alíquota.
    """
    editado = aplicar_edicao(_regime(), aliquotas={"icms": Decimal("0.12")})

    por_codigo = {t.codigo: t for t in editado.tributos}

    assert por_codigo["icms"].compoe_icms is True
    assert por_codigo["pis"].base_pode_excluir_icms is True


def test_desligar_tributo_pela_tela():
    editado = aplicar_edicao(_regime(), ativos={"cofins": False})

    assert [t.codigo for t in editado.ativos] == ["icms", "pis"]


def test_edicao_nao_altera_o_regime_original():
    """
    O regime vem do YAML e é reaproveitado entre interações. Se a edição
    o mutasse, a alíquota digitada vazaria para a próxima simulação.
    """
    original = _regime()
    aplicar_edicao(original, aliquotas={"icms": Decimal("0.25")})

    assert original.tributos[0].aliquota == Decimal("0.17")


def test_codigo_desconhecido_e_recusado():
    with pytest.raises(ValueError, match="não tem o\\(s\\) tributo\\(s\\): ibs"):
        aplicar_edicao(_regime(), aliquotas={"ibs": Decimal("0.1785")})


def test_aliquota_invalida_digitada_na_tela_e_recusada():
    """
    A validação do Tributo é reexecutada na edição: uma alíquota por
    dentro de 150% não chega ao cálculo.
    """
    with pytest.raises(ValueError, match="não deixa receita líquida"):
        aplicar_edicao(_regime(), aliquotas={"icms": Decimal("1.5")})


def test_float_digitado_na_tela_e_recusado():
    """
    O number_input do Streamlit devolve float. A tela precisa converter
    com Decimal(str(valor)); se esquecer, o erro aparece aqui.
    """
    with pytest.raises(TypeError, match="Decimal"):
        aplicar_edicao(_regime(), aliquotas={"icms": 0.18})


# ---------------------------------------------------------------------
# Cascata
# ---------------------------------------------------------------------
def test_cascata_comeca_no_bruto_e_termina_no_liquido():
    resultado = apurar_de_preco_bruto(Decimal("100"), _regime())
    passos = montar_cascata(resultado)

    assert passos[0].rotulo == "Faturamento bruto"
    assert passos[0].tipo == TIPO_TOTAL
    assert arredondar_moeda(passos[0].valor) == Decimal("100.00")

    assert passos[-1].rotulo == "Receita líquida"
    assert passos[-1].tipo == TIPO_TOTAL
    assert arredondar_moeda(passos[-1].valor) == Decimal("73.75")


def test_cascata_tem_um_passo_por_tributo_ativo():
    resultado = apurar_de_preco_bruto(Decimal("100"), _regime())
    passos = montar_cascata(resultado)

    # Faturamento + 3 tributos + receita líquida
    assert len(passos) == 5
    assert [p.rotulo for p in passos[1:-1]] == ["ICMS", "PIS", "COFINS"]
    assert all(p.tipo == TIPO_VARIACAO for p in passos[1:-1])


def test_tributos_entram_como_deducao():
    """Valor negativo: a cascata mostra o que sai do faturamento."""
    resultado = apurar_de_preco_bruto(Decimal("100"), _regime())
    passos = montar_cascata(resultado)

    assert all(p.valor < 0 for p in passos[1:-1])


def test_a_cascata_fecha_com_a_apuracao():
    """
    O teste que importa: somar o faturamento com as deduções tem de dar
    exatamente a receita líquida. Se não fechar, o gráfico conta uma
    história diferente da dos cartões.
    """
    for regime in (_regime(),
                   regime_aliquota_unica(Decimal("0.265"), modo=MODO_POR_FORA)):
        resultado = apurar_de_preco_bruto(Decimal("1234.56"), regime)
        passos = montar_cascata(resultado)

        soma = passos[0].valor + sum(p.valor for p in passos[1:-1])

        assert arredondar_moeda(soma) == arredondar_moeda(passos[-1].valor)