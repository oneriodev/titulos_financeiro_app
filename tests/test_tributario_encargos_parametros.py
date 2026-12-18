"""
Testes da leitura da seção de encargos do tax_rates.yaml.

Os dicionários são montados no próprio teste, sem tocar em disco: o que
está em prova é a conversão e a validação, não a existência do arquivo.
O arquivo de verdade tem um teste só, no fim, conferindo que ele carrega.
"""

from decimal import Decimal

import pytest

from src.analises.tributario.modelos import BASE_FOLHA, BASE_RESULTADO
from src.analises.tributario.motor.parametros import (
    carregar_parametros,
    montar_parametros,
)

# Regime mínimo, só para o montar_parametros não recusar o dicionário.
REGIME_MINIMO = {
    "atual": {
        "nome": "Atual",
        "tributos": [
            {
                "codigo": "icms",
                "nome": "ICMS",
                "aliquota": 0.17,
                "modo": "dentro",
            }
        ],
    }
}


def montar(encargos):
    return montar_parametros({"regimes": REGIME_MINIMO, "encargos": encargos})


def test_arquivo_sem_encargos_continua_valido():
    """Quem só simula a venda não precisa declarar encargo nenhum."""
    parametros = montar_parametros({"regimes": REGIME_MINIMO})
    assert parametros.encargos == ()


def test_le_um_encargo_simples():
    parametros = montar(
        [
            {
                "codigo": "inss_patronal",
                "nome": "INSS patronal",
                "base": "folha",
                "aliquota": 0.20,
            }
        ]
    )

    (encargo,) = parametros.encargos
    assert encargo.codigo == "inss_patronal"
    assert encargo.base == BASE_FOLHA
    assert encargo.aliquota == Decimal("0.20")
    assert encargo.ativo is True


def test_aliquota_do_yaml_nao_herda_erro_do_float():
    """
    O ponto da conversão via str(): Decimal(0.058) seria
    0.0580000000000000029..., e o número apareceria errado na tela.
    """
    parametros = montar(
        [
            {
                "codigo": "terceiros",
                "nome": "Terceiros",
                "base": "folha",
                "aliquota": 0.058,
            }
        ]
    )
    assert parametros.encargos[0].aliquota == Decimal("0.058")


def test_le_o_adicional_quando_declarado():
    parametros = montar(
        [
            {
                "codigo": "irpj",
                "nome": "IRPJ",
                "base": "resultado",
                "aliquota": 0.15,
                "adicional_aliquota": 0.10,
                "adicional_limite": 20000,
            }
        ]
    )

    encargo = parametros.encargos[0]
    assert encargo.base == BASE_RESULTADO
    assert encargo.adicional_aliquota == Decimal("0.10")
    assert encargo.adicional_limite == Decimal("20000")


def test_adicional_ausente_vale_zero():
    """
    Sem faixa declarada, o adicional é zero e não produz valor — por
    isso o cálculo não precisa de condicional.
    """
    parametros = montar(
        [
            {
                "codigo": "csll",
                "nome": "CSLL",
                "base": "resultado",
                "aliquota": 0.09,
            }
        ]
    )
    encargo = parametros.encargos[0]
    assert encargo.adicional_aliquota == Decimal("0")
    assert encargo.adicional_limite == Decimal("0")


def test_observacao_e_preservada():
    """
    A observação é o que diz na tela que o FGTS não é tributo, e que RAT
    e Terceiros variam por empresa.
    """
    parametros = montar(
        [
            {
                "codigo": "fgts",
                "nome": "FGTS",
                "base": "folha",
                "aliquota": 0.08,
                "observacao": "Depósito do trabalhador.",
            }
        ]
    )
    assert parametros.encargos[0].observacao == "Depósito do trabalhador."


def test_encargos_ativos_filtra_os_desligados():
    parametros = montar(
        [
            {
                "codigo": "a",
                "nome": "A",
                "base": "folha",
                "aliquota": 0.1,
                "ativo": True,
            },
            {
                "codigo": "b",
                "nome": "B",
                "base": "folha",
                "aliquota": 0.1,
                "ativo": False,
            },
        ]
    )
    assert [e.codigo for e in parametros.encargos_ativos] == ["a"]


@pytest.mark.parametrize(
    "campo", ["codigo", "nome", "base", "aliquota"]
)
def test_campo_obrigatorio_ausente_e_recusado(campo):
    completo = {
        "codigo": "x",
        "nome": "X",
        "base": "folha",
        "aliquota": 0.1,
    }
    del completo[campo]

    with pytest.raises(ValueError, match=f"'{campo}'"):
        montar([completo])


def test_base_invalida_e_recusada():
    with pytest.raises(ValueError, match="inválida"):
        montar(
            [
                {
                    "codigo": "x",
                    "nome": "X",
                    "base": "patrimonio",
                    "aliquota": 0.1,
                }
            ]
        )


def test_aliquota_nao_numerica_e_recusada():
    with pytest.raises(TypeError, match="não é um número"):
        montar(
            [
                {
                    "codigo": "x",
                    "nome": "X",
                    "base": "folha",
                    "aliquota": True,
                }
            ]
        )


def test_arquivo_do_projeto_carrega_com_os_encargos():
    """
    Único teste que toca o arquivo de verdade: garante que a seção nova
    não quebrou o YAML e que os encargos esperados estão declarados.
    Não confere alíquota — ela muda, e teste não é lugar de fixar valor
    tributário.
    """
    parametros = carregar_parametros()
    codigos = {e.codigo for e in parametros.encargos}

    assert {"inss_patronal", "fgts", "irpj", "csll"} <= codigos