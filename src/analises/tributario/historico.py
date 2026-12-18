"""
Leitura do histórico de cenários salvos.

Módulo puro: recebe os resumos que vieram do banco e devolve a série e
os indicadores da comparação no tempo. Não importa Streamlit e não
consulta o banco — quem faz as duas coisas é a aba.

Os valores chegam em Decimal e assim permanecem nos indicadores. Só a
série destinada ao gráfico converte para float, porque o Plotly não
plota Decimal; a conversão está isolada numa função só.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

import pandas as pd

from src.analises.tributario.persistencia.repositorio import ResumoCenario

CEM = Decimal("100")

COLUNA_CENARIO = "Cenário"
COLUNA_QUANDO = "Quando"
COLUNA_CARGA = "Carga efetiva (%)"
COLUNA_TOTAL = "Total"


@dataclass(frozen=True)
class ResumoHistorico:
    """
    Os números da comparação entre o cenário mais antigo e o mais novo.

    A variação é em PONTOS percentuais, não em porcentagem: sair de 20%
    para 25% é um aumento de 5 pontos. Chamar isso de "aumento de 25%"
    diria outra coisa, e é um erro corriqueiro em relatório tributário.
    """

    quantidade: int
    carga_media: Decimal
    carga_inicial: Decimal
    carga_final: Decimal
    variacao_pontos: Decimal


def ordenar_por_data(
    cenarios: list[ResumoCenario],
) -> list[ResumoCenario]:
    """
    Do mais antigo para o mais novo.

    O repositório devolve do mais recente para o mais antigo, que é o
    que a listagem da tela quer. Série temporal precisa do contrário.
    O id desempata cenários salvos no mesmo segundo.
    """
    return sorted(cenarios, key=lambda c: (c.criado_em, c.id))


def resumir(cenarios: list[ResumoCenario]) -> ResumoHistorico | None:
    """
    Indicadores do conjunto, ou None quando não há cenário salvo.

    Devolver None em vez de um resumo zerado é proposital: zero é um
    valor legítimo de carga, e a tela precisa distinguir "não há dado"
    de "a carga é zero".
    """
    if not cenarios:
        return None

    ordenados = ordenar_por_data(cenarios)
    cargas = [c.carga_efetiva for c in ordenados]

    inicial = cargas[0]
    final = cargas[-1]

    return ResumoHistorico(
        quantidade=len(ordenados),
        carga_media=sum(cargas) / len(cargas),
        carga_inicial=inicial,
        carga_final=final,
        variacao_pontos=(final - inicial) * CEM,
    )


def montar_serie(cenarios: list[ResumoCenario]) -> pd.DataFrame:
    """
    Série pronta para os gráficos, do mais antigo para o mais novo.

    Aqui, e só aqui, o Decimal vira float: é a fronteira com o Plotly,
    que não plota Decimal. A precisão dos indicadores não passa por
    esta função.
    """
    ordenados = ordenar_por_data(cenarios)

    return pd.DataFrame(
        {
            COLUNA_CENARIO: [c.nome for c in ordenados],
            COLUNA_QUANDO: [c.criado_em for c in ordenados],
            COLUNA_CARGA: [float(c.carga_efetiva * CEM) for c in ordenados],
            COLUNA_TOTAL: [float(c.total_tributos) for c in ordenados],
        }
    )


def regimes_presentes(cenarios: list[ResumoCenario]) -> list[str]:
    """Códigos de regime que aparecem no histórico, em ordem."""
    return sorted({c.regime for c in cenarios})


def filtrar_por_regime(
    cenarios: list[ResumoCenario], regime: str | None
) -> list[ResumoCenario]:
    """
    Recorta por regime. Sem regime informado, devolve tudo.

    Comparar carga entre regimes diferentes na mesma linha enganaria: a
    Reforma é por fora e o regime atual é por dentro, então a série
    misturada mostraria um degrau que é de método, não de tributação.
    """
    if not regime:
        return list(cenarios)
    return [c for c in cenarios if c.regime == regime]
