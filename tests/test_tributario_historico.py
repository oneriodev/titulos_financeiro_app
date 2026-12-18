"""
Testes do histórico de cenários.

Os resumos são construídos à mão, sem banco: o que está em teste aqui é
a conta sobre a lista, não a leitura do SQLAlchemy — essa já tem teste
próprio em test_tributario_persistencia.py.
"""

from datetime import datetime
from decimal import Decimal

import pytest

from src.analises.tributario.historico import (
    COLUNA_CARGA,
    COLUNA_CENARIO,
    filtrar_por_regime,
    montar_serie,
    ordenar_por_data,
    regimes_presentes,
    resumir,
)
from src.analises.tributario.persistencia.repositorio import ResumoCenario


def cenario(
    id_cenario: int,
    nome: str,
    dia: int,
    carga: str,
    regime: str = "atual",
) -> ResumoCenario:
    """Resumo mínimo para os testes, com os campos que o histórico lê."""
    return ResumoCenario(
        id=id_cenario,
        nome=nome,
        criado_em=datetime(2026, 12, dia, 10, 0),
        criado_por="onerio",
        regime=regime,
        observacao=None,
        faturamento_bruto=Decimal("100000"),
        total_tributos=Decimal("100000") * Decimal(carga),
        receita_liquida=Decimal("100000") * (1 - Decimal(carga)),
        carga_efetiva=Decimal(carga),
    )


@pytest.fixture
def tres_cenarios():
    """Salvos fora de ordem de propósito."""
    return [
        cenario(2, "Meio", 10, "0.25"),
        cenario(3, "Novo", 15, "0.30"),
        cenario(1, "Antigo", 5, "0.20"),
    ]


def test_ordena_do_mais_antigo_para_o_mais_novo(tres_cenarios):
    nomes = [c.nome for c in ordenar_por_data(tres_cenarios)]
    assert nomes == ["Antigo", "Meio", "Novo"]


def test_resumo_conta_os_cenarios(tres_cenarios):
    assert resumir(tres_cenarios).quantidade == 3


def test_carga_media_e_media_simples(tres_cenarios):
    assert resumir(tres_cenarios).carga_media == Decimal("0.25")


def test_inicial_e_final_seguem_a_data_e_nao_a_ordem_da_lista(tres_cenarios):
    """
    A lista chega fora de ordem; o primeiro e o último são por data.
    """
    resumo = resumir(tres_cenarios)
    assert resumo.carga_inicial == Decimal("0.20")
    assert resumo.carga_final == Decimal("0.30")


def test_variacao_em_pontos_percentuais(tres_cenarios):
    """
    De 20% para 30% são 10 pontos. Não 10%, nem 50%.
    """
    assert resumir(tres_cenarios).variacao_pontos == Decimal("10.00")


def test_variacao_negativa_quando_a_carga_cai():
    cenarios = [cenario(1, "A", 5, "0.30"), cenario(2, "B", 10, "0.25")]
    assert resumir(cenarios).variacao_pontos == Decimal("-5.00")


def test_lista_vazia_devolve_none():
    """
    None, e não um resumo zerado: zero é carga legítima, e a tela
    precisa distinguir "não há dado" de "a carga é zero".
    """
    assert resumir([]) is None


def test_um_cenario_so_tem_variacao_zero():
    resumo = resumir([cenario(1, "Único", 5, "0.2625")])
    assert resumo.quantidade == 1
    assert resumo.variacao_pontos == Decimal("0.00")


def test_serie_sai_ordenada_e_em_percentual(tres_cenarios):
    serie = montar_serie(tres_cenarios)
    assert list(serie[COLUNA_CENARIO]) == ["Antigo", "Meio", "Novo"]
    assert list(serie[COLUNA_CARGA]) == [20.0, 25.0, 30.0]


def test_serie_converte_para_float_para_o_plotly(tres_cenarios):
    serie = montar_serie(tres_cenarios)
    assert all(isinstance(v, float) for v in serie[COLUNA_CARGA])


def test_regimes_presentes_sem_repetir():
    cenarios = [
        cenario(1, "A", 5, "0.20", regime="atual"),
        cenario(2, "B", 6, "0.26", regime="reforma"),
        cenario(3, "C", 7, "0.21", regime="atual"),
    ]
    assert regimes_presentes(cenarios) == ["atual", "reforma"]


def test_filtro_por_regime():
    cenarios = [
        cenario(1, "A", 5, "0.20", regime="atual"),
        cenario(2, "B", 6, "0.26", regime="reforma"),
    ]
    assert [c.nome for c in filtrar_por_regime(cenarios, "reforma")] == ["B"]


def test_filtro_sem_regime_devolve_tudo(tres_cenarios):
    assert len(filtrar_por_regime(tres_cenarios, None)) == 3