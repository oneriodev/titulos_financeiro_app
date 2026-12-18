"""
Aba de histórico dos cenários tributários.

Só desenha: a consulta é do repositório e as contas são do
src/analises/tributario/historico.py.
"""

import streamlit as st

from src.analises.tributario.historico import (
    COLUNA_CARGA,
    COLUNA_CENARIO,
    COLUNA_QUANDO,
    filtrar_por_regime,
    montar_serie,
    ordenar_por_data,
    regimes_presentes,
    resumir,
)
from src.analises.tributario.motor.arredondamento import (
    formatar_moeda,
    formatar_percentual,
)
from src.analises.tributario.persistencia.repositorio import (
    garantir_banco,
    listar_cenarios,
)
from src.core.visualization.charts import (
    grafico_barras_vertical,
    grafico_linha_percentual,
)

TODOS = "Todos"


def _seletor_de_regime(cenarios) -> str | None:
    """
    Recorte por regime, com "Todos" como padrão.

    O aviso existe porque misturar regimes numa linha só produz um
    degrau que vem do método de incidência, não da tributação.
    """
    regimes = regimes_presentes(cenarios)

    if len(regimes) < 2:
        return None

    escolha = st.selectbox(
        "Regime",
        options=[TODOS, *regimes],
        key="tributario_historico_regime",
    )

    if escolha == TODOS:
        st.caption(
            "Há cenários de regimes diferentes na mesma série. "
            "Regime atual é por dentro e a Reforma é por fora, então "
            "parte da diferença vem do método, não da carga."
        )
        return None

    return escolha


def _indicadores(resumo) -> None:
    """Os quatro números do conjunto."""
    colunas = st.columns(4)

    with colunas[0]:
        st.metric(
            "Cenários salvos",
            resumo.quantidade,
            help="Quantidade de simulações no recorte selecionado.",
        )

    with colunas[1]:
        st.metric(
            "Carga média",
            formatar_percentual(resumo.carga_media),
            help="Média simples das cargas efetivas, sem ponderar por faturamento.",
        )

    with colunas[2]:
        st.metric(
            "Carga mais recente",
            formatar_percentual(resumo.carga_final),
            help="Carga efetiva do cenário salvo por último.",
        )

    with colunas[3]:
        # Pontos percentuais, não porcentagem: de 20% para 25% são 5
        # pontos. O rótulo diz isso para não ser lido como +25%.
        st.metric(
            "Variação",
            f"{resumo.variacao_pontos:+.2f} p.p.",
            help=(
                "Diferença em pontos percentuais entre o primeiro e o "
                "último cenário do recorte."
            ),
        )


def _tabela(cenarios) -> None:
    """Lista completa, do mais recente para o mais antigo."""
    linhas = [
        {
            "Quando": c.criado_em.strftime("%d/%m/%Y %H:%M"),
            "Cenário": c.nome,
            "Regime": c.regime,
            "Faturamento": formatar_moeda(c.faturamento_bruto),
            "Tributos": formatar_moeda(c.total_tributos),
            "Receita líquida": formatar_moeda(c.receita_liquida),
            "Carga efetiva": formatar_percentual(c.carga_efetiva),
            "Por": c.criado_por,
        }
        for c in reversed(ordenar_por_data(cenarios))
    ]

    st.dataframe(linhas, width="stretch", hide_index=True)


def renderizar_aba_historico(contexto) -> None:
    """
    Desenha a comparação dos cenários no tempo.

    Recebe o ContextoAnalise por uniformidade com as outras abas, mas
    não o usa: esta análise não parte de arquivo nenhum.
    """
    try:
        garantir_banco()
        cenarios = listar_cenarios()
    except Exception:
        st.error("Não foi possível ler os cenários salvos.")
        return

    if not cenarios:
        st.info(
            "Nenhum cenário salvo ainda. Monte uma simulação na aba "
            "**Simulador** e salve para começar a comparar."
        )
        return

    regime = _seletor_de_regime(cenarios)
    recorte = filtrar_por_regime(cenarios, regime)

    resumo = resumir(recorte)
    if resumo is None:
        st.warning("Nenhum cenário neste regime.")
        return

    _indicadores(resumo)

    st.divider()

    serie = montar_serie(recorte)

    if len(serie) < 2:
        st.caption(
            "Com um único cenário não há série para comparar. "
            "Salve outro para ver a evolução."
        )
    else:
        st.plotly_chart(
            grafico_linha_percentual(
                serie,
                coluna_x=COLUNA_QUANDO,
                coluna_y=COLUNA_CARGA,
                titulo="Carga efetiva ao longo do tempo",
            ),
            width="stretch",
        )

    st.plotly_chart(
        grafico_barras_vertical(
            serie,
            coluna_categoria=COLUNA_CENARIO,
            titulo="Total de tributos por cenário",
        ),
        width="stretch",
    )

    st.divider()
    st.subheader("Cenários")
    _tabela(recorte)