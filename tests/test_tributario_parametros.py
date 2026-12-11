"""
Testes da leitura do config/tax_rates.yaml.

Separados dos testes de cálculo: aqui o que importa é a conversão e a
validação do arquivo de parâmetros, não a matemática do imposto.

A maior parte dos testes monta o dicionário no próprio teste, sem tocar
em disco. Dois deles leem o arquivo real do projeto — de propósito, para
que um YAML quebrado ou sem procedência apareça aqui e não na tela.
"""

from decimal import Decimal

import pytest

from src.analises.tributario.modelos import MODO_POR_DENTRO, MODO_POR_FORA
from src.analises.tributario.motor.parametros import (
    carregar_parametros,
    montar_parametros,
    para_decimal,
)

YAML_MINIMO = {
    "versao": 1,
    "atualizado_em": "2026-12-11",
    "fonte": "Teste",
    "opcoes": {"excluir_icms_da_base": True},
    "regimes": {
        "atual": {
            "nome": "Regime atual",
            "tributos": [
                {
                    "codigo": "icms",
                    "nome": "ICMS",
                    "aliquota": 0.17,
                    "modo": "dentro",
                    "compoe_icms": True,
                },
                {
                    "codigo": "pis",
                    "nome": "PIS",
                    "aliquota": 0.0165,
                    "modo": "dentro",
                    "base_pode_excluir_icms": True,
                },
            ],
        }
    },
}


# ---------------------------------------------------------------------
# Conversão de números
# ---------------------------------------------------------------------
def test_aliquota_float_do_yaml_nao_herda_o_erro_binario():
    """
    O YAML entrega 0.17 como float, e Decimal(0.17) vale
    0,17000000000000001332267629550187848508358001708984375.

    A conversão via str() é o que mantém a alíquota exata. Este teste
    existe porque o erro seria invisível: a tela mostraria 17% e a conta
    estaria errada na décima casa, acumulando na cascata.
    """
    convertida = para_decimal(0.17, "teste")

    assert convertida == Decimal("0.17")
    assert str(convertida) == "0.17"


def test_aliquota_pode_vir_como_texto_ou_inteiro():
    """
    Quem edita o YAML pode escrever 0 em vez de 0.0, ou usar aspas.
    Nenhum dos dois deve virar erro.
    """
    assert para_decimal(0, "teste") == Decimal("0")
    assert para_decimal("0.0865", "teste") == Decimal("0.0865")


def test_booleano_nao_e_aceito_como_aliquota():
    """
    Em Python, True vale 1. Um `aliquota: true` digitado por engano se
    transformaria em alíquota de 100% sem nenhum aviso.
    """
    with pytest.raises(TypeError, match="não é um número"):
        para_decimal(True, "teste")


def test_texto_sem_numero_e_recusado():
    with pytest.raises(ValueError, match="não é um número válido"):
        para_decimal("dezessete por cento", "teste")


# ---------------------------------------------------------------------
# Montagem a partir do dicionário
# ---------------------------------------------------------------------
def test_montar_parametros_converte_regimes_e_opcoes():
    parametros = montar_parametros(YAML_MINIMO)

    regime = parametros.regime("atual")

    assert regime.nome == "Regime atual"
    assert [t.codigo for t in regime.tributos] == ["icms", "pis"]
    assert regime.tributos[0].aliquota == Decimal("0.17")
    assert regime.tributos[0].compoe_icms is True
    assert regime.tributos[1].base_pode_excluir_icms is True
    assert parametros.opcoes.excluir_icms_da_base is True
    assert parametros.atualizado_em == "2026-12-11"


def test_tributo_sem_campo_obrigatorio_e_recusado():
    """
    Faltando o modo, o motor não sabe se o imposto está dentro ou fora do
    preço — a diferença entre 26,5% e 20,95%. Melhor falhar ao carregar.
    """
    dados = {
        "regimes": {
            "atual": {
                "tributos": [
                    {"codigo": "icms", "nome": "ICMS", "aliquota": 0.17}
                ]
            }
        }
    }

    with pytest.raises(ValueError, match="campo obrigatório 'modo'"):
        montar_parametros(dados)


def test_regime_sem_tributos_e_recusado():
    dados = {"regimes": {"vazio": {"nome": "Vazio", "tributos": []}}}

    with pytest.raises(ValueError, match="não declara nenhum tributo"):
        montar_parametros(dados)


def test_arquivo_sem_regimes_e_recusado():
    with pytest.raises(ValueError, match="nenhum regime"):
        montar_parametros({"versao": 1})


def test_regime_inexistente_informa_os_disponiveis():
    """
    A mensagem lista os regimes existentes: quem errou o código do
    regime descobre o certo sem abrir o YAML.
    """
    parametros = montar_parametros(YAML_MINIMO)

    with pytest.raises(KeyError, match="Disponíveis: atual"):
        parametros.regime("reforma")


# ---------------------------------------------------------------------
# Arquivo real do projeto
# ---------------------------------------------------------------------
def test_arquivo_do_projeto_carrega_com_os_dois_regimes():
    """
    Lê o config/tax_rates.yaml de verdade. Pega erro de indentação e
    campo faltando antes de o app subir.
    """
    parametros = carregar_parametros()

    assert "atual" in parametros.regimes
    assert "reforma" in parametros.regimes
    assert parametros.regime("atual").modo == MODO_POR_DENTRO
    assert parametros.regime("reforma").modo == MODO_POR_FORA


def test_arquivo_do_projeto_declara_a_origem_das_aliquotas():
    """
    Um simulador tributário sem procedência dos parâmetros convida o
    operador a confiar demais no número. A tela mostra esses campos, e
    aqui eles são obrigatórios: YAML sem data e sem fonte não passa.
    """
    parametros = carregar_parametros()

    assert parametros.atualizado_em.strip() != ""
    assert parametros.fonte.strip() != ""