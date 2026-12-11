"""
Testes da conversão entre alíquotas por dentro e por fora.

Esta conversão é a base de toda comparação entre o regime atual e a
Reforma. Se ela estiver errada, todos os números do simulador ficam
errados sem que nada quebre na tela — por isso é o primeiro teste.
"""

from decimal import Decimal

import pytest

from src.analises.tributario.motor.aliquotas import (
    por_dentro_para_por_fora,
    por_fora_para_por_dentro,
)
from src.analises.tributario.motor.arredondamento import arredondar_taxa


def test_iva_de_26_5_por_fora_equivale_a_20_95_por_dentro():
    """
    Caso de referência do documento de contexto.

    Um imposto de R$ 26,50 dentro de um preço final de R$ 126,50 pesa
    20,95% desse preço, não 26,5%. É o número que impede a conclusão
    errada de que a Reforma é mais cara só porque a alíquota é maior.
    """
    equivalente = por_fora_para_por_dentro(Decimal("0.265"))

    assert arredondar_taxa(equivalente) == Decimal("0.2095")


def test_20_por_dentro_equivale_a_25_por_fora():
    """
    R$ 20,00 contidos em R$ 100,00 são os mesmos R$ 20,00 somados a
    R$ 80,00 de valor líquido: 20% por dentro, 25% por fora.
    """
    assert por_dentro_para_por_fora(Decimal("0.20")) == Decimal("0.25")


def test_conversao_de_ida_e_volta_devolve_a_aliquota_original():
    """
    Converter para o outro modo e voltar tem de fechar.

    Testa a propriedade, não um valor específico: pega erro de sinal ou
    de fórmula invertida em qualquer alíquota, não só nas escolhidas.
    """
    for original in ("0.05", "0.17", "0.2625", "0.50"):
        aliquota = Decimal(original)
        voltou = por_fora_para_por_dentro(por_dentro_para_por_fora(aliquota))

        assert arredondar_taxa(voltou) == arredondar_taxa(aliquota)


def test_aliquota_zero_continua_zero_nos_dois_sentidos():
    """
    Produto com alíquota zero (cesta básica) é caso real, não exceção.
    Zero legítimo precisa atravessar o motor sem erro.
    """
    assert por_fora_para_por_dentro(Decimal("0")) == Decimal("0")
    assert por_dentro_para_por_fora(Decimal("0")) == Decimal("0")


def test_aliquota_por_dentro_de_100_por_cento_nao_tem_equivalente():
    """
    Com 100% por dentro não sobra valor líquido para servir de base ao
    cálculo por fora: a conversão é impossível e precisa falhar alto, em
    vez de devolver infinito ou estourar com ZeroDivisionError.
    """
    with pytest.raises(ValueError, match="não sobraria valor líquido"):
        por_dentro_para_por_fora(Decimal("1"))


def test_aliquota_negativa_e_recusada():
    """Alíquota negativa é erro de digitação, não cenário."""
    with pytest.raises(ValueError, match="negativa"):
        por_fora_para_por_dentro(Decimal("-0.1"))


def test_float_e_recusado_na_conversao():
    """
    Aceitar float aqui deixaria o erro binário entrar no motor sem
    aviso. O motor prefere recusar a calcular com precisão duvidosa.
    """
    with pytest.raises(TypeError, match="Decimal"):
        por_fora_para_por_dentro(0.265)