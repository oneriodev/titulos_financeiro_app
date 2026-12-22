"""
Construção dos gráficos com Plotly.
"""

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from config.settings import (
    ALTURA_GRAFICO,
    COR_ACUMULADO,
    COR_ALERTA,
    COR_PRIMARIA,
    ESCALA_CORES,
)

# Sequência DISCRETA de cores, para gráficos de várias séries.
#
# Diferente de ESCALA_CORES, que é o nome de uma escala CONTÍNUA (usada
# em color_continuous_scale nas barras). Passar aquela como
# color_discrete_sequence faz o Plotly percorrer a string letra a letra
# e tentar usar "B" como cor.
#
# Começa pelas cores do projeto, para as primeiras séries manterem a
# identidade visual, e continua com uma paleta qualitativa quando
# houver mais séries do que cores próprias.
SEQUENCIA_DISCRETA = [
    COR_PRIMARIA,
    COR_ACUMULADO,
    COR_ALERTA,
    *px.colors.qualitative.Set2,
]


def _aplicar_layout(fig: go.Figure, titulo: str) -> go.Figure:
    fig.update_layout(
        title=titulo,
        height=ALTURA_GRAFICO,
        margin=dict(l=40, r=20, t=60, b=40),
        separators=",.",  # vírgula decimal e ponto para milhar
        showlegend=False,
    )
    return fig


def grafico_evolucao(dados: pd.DataFrame, granularidade: str) -> go.Figure:
    """Linha com a evolução dos valores ao longo do tempo."""
    periodo = "mês" if granularidade == "mensal" else "semana"

    fig = px.line(
        dados,
        x="Período",
        y="Total",
        markers=True,
        color_discrete_sequence=[COR_PRIMARIA],
    )
    fig.update_traces(
        line=dict(width=3),
        hovertemplate="<b>%{x}</b><br>Total: R$ %{y:,.2f}<extra></extra>",
    )
    fig.update_yaxes(tickprefix="R$ ", tickformat=",.0f")
    return _aplicar_layout(fig, f"Evolução dos gastos por {periodo}")


def grafico_barras_vertical(
    dados: pd.DataFrame, coluna_categoria: str, titulo: str
) -> go.Figure:
    """Barras verticais ordenadas da maior para a menor."""
    fig = px.bar(
        dados,
        x=coluna_categoria,
        y="Total",
        color="Total",
        color_continuous_scale=ESCALA_CORES,
    )
    fig.update_traces(
        hovertemplate="<b>%{x}</b><br>Total: R$ %{y:,.2f}<extra></extra>"
    )
    fig.update_xaxes(categoryorder="total descending", tickangle=-30, title=None)
    fig.update_yaxes(tickprefix="R$ ", tickformat=",.0f")
    fig.update_layout(coloraxis_showscale=False)
    return _aplicar_layout(fig, titulo)


def grafico_barras_horizontal(
    dados: pd.DataFrame, coluna_categoria: str, titulo: str
) -> go.Figure:
    """Barras horizontais, maior valor no topo."""
    fig = px.bar(
        dados.sort_values("Total"),
        x="Total",
        y=coluna_categoria,
        orientation="h",
        color="Total",
        color_continuous_scale=ESCALA_CORES,
    )
    fig.update_traces(
        hovertemplate="<b>%{y}</b><br>Total: R$ %{x:,.2f}<extra></extra>"
    )
    fig.update_xaxes(tickprefix="R$ ", tickformat=",.0f")
    fig.update_yaxes(title=None)
    fig.update_layout(coloraxis_showscale=False)
    return _aplicar_layout(fig, titulo)


def grafico_barras_ordenado(
    dados: pd.DataFrame, coluna_categoria: str, titulo: str
) -> go.Figure:
    """
    Barras verticais que preservam a ordem recebida.

    Diferente de grafico_barras_vertical, que ordena pelo valor: aqui a
    sequência das categorias é o que importa (faixas de prazo, dias da
    semana), e reordenar por valor atrapalharia a leitura.
    """
    fig = px.bar(
        dados,
        x=coluna_categoria,
        y="Total",
        color="Total",
        color_continuous_scale=ESCALA_CORES,
    )
    fig.update_traces(
        hovertemplate="<b>%{x}</b><br>Total: R$ %{y:,.2f}<extra></extra>"
    )
    fig.update_xaxes(
        categoryorder="array",
        categoryarray=dados[coluna_categoria],
        title=None,
    )
    fig.update_yaxes(tickprefix="R$ ", tickformat=",.0f")
    fig.update_layout(coloraxis_showscale=False)
    return _aplicar_layout(fig, titulo)


def grafico_desembolso(
    dados: pd.DataFrame,
    data_corte: pd.Timestamp,
    rotulo_vencido: str,
    titulo: str,
) -> go.Figure:
    """
    Barras com o valor de cada dia e linha com o total acumulado.

    As barras de dias já vencidos ganham cor de alerta, e uma linha
    tracejada marca a data do relatório, separando passado e futuro.
    """
    cores = [
        COR_ALERTA if situacao == rotulo_vencido else COR_PRIMARIA
        for situacao in dados["Situação"]
    ]

    fig = make_subplots(specs=[[{"secondary_y": True}]])

    fig.add_trace(
        go.Bar(
            x=dados["Data"],
            y=dados["Total"],
            marker_color=cores,
            name="Do dia",
            customdata=dados["Títulos"],
            hovertemplate="<b>%{x|%d/%m/%Y}</b><br>Do dia: R$ %{y:,.2f}"
                          "<br>Títulos: %{customdata}<extra></extra>",
        ),
        secondary_y=False,
    )

    fig.add_trace(
        go.Scatter(
            x=dados["Data"],
            y=dados["Acumulado"],
            mode="lines+markers",
            line=dict(color=COR_ACUMULADO, width=3),
            name="Acumulado",
            hovertemplate="<b>%{x|%d/%m/%Y}</b>"
                          "<br>Acumulado: R$ %{y:,.2f}<extra></extra>",
        ),
        secondary_y=True,
    )

    # Meio dia antes do corte: a linha cai entre as barras, não sobre uma delas
    fig.add_vline(
        x=(data_corte - pd.Timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M:%S"),
        line_dash="dash",
        line_color=COR_ALERTA,
        annotation_text=f"Posição em {data_corte.strftime('%d/%m')}",
        annotation_position="top left",
    )

    fig.update_xaxes(title=None, tickformat="%d/%m")
    fig.update_yaxes(tickprefix="R$ ", tickformat=",.0f", secondary_y=False)
    fig.update_yaxes(
        tickprefix="R$ ", tickformat=",.0f", showgrid=False, secondary_y=True
    )

    fig = _aplicar_layout(fig, titulo)
    fig.update_layout(
        showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
    )
    return fig


def grafico_cascata(
    rotulos: list,
    valores: list,
    ancoras: list,
    titulo: str,
) -> go.Figure:
    """
    Cascata genérica: âncoras de valor absoluto e degraus de variação.

    Recebe listas puras de propósito. O núcleo compartilhado não deve
    conhecer os tipos de um módulo de análise, então quem chama traduz os
    seus passos para estas três listas. Serve tanto para a cascata
    tributária quanto para a cascata gerencial.

    ancoras marca com True os pontos que são valor absoluto (faturamento
    e receita líquida) e com False os degraus que somam sobre o anterior.
    É o que faz as barras do meio aparecerem como dedução, e não como
    valor cheio.

    A soma dos degraus é responsabilidade de quem calcula, não do gráfico.
    """
    fig = go.Figure(
        go.Waterfall(
            orientation="v",
            measure=[
                "absolute" if ancora else "relative" for ancora in ancoras
            ],
            x=list(rotulos),
            y=[float(valor) for valor in valores],
            totals={"marker": {"color": COR_PRIMARIA}},
            decreasing={"marker": {"color": COR_ALERTA}},
            increasing={"marker": {"color": COR_ACUMULADO}},
            connector={"line": {"color": "#808495", "width": 1}},
            hovertemplate="<b>%{x}</b><br>R$ %{y:,.2f}<extra></extra>",
        )
    )

    fig.update_yaxes(tickprefix="R$ ", tickformat=",.0f")
    fig.update_xaxes(title=None)

    return _aplicar_layout(fig, titulo)


def grafico_linha_percentual(
    dados: pd.DataFrame,
    coluna_x: str,
    coluna_y: str,
    titulo: str,
    coluna_serie: str | None = None,
) -> go.Figure:
    """
    Linha de um indicador percentual ao longo do tempo.

    Existe ao lado de grafico_evolucao, e não no lugar dele, porque
    aquele formata o eixo em reais e monta o título pela granularidade
    do período. Indicador percentual precisa de outro eixo e de outra
    leitura; forçar um só gráfico para os dois casos encheria a função
    de condicionais.

    Com coluna_serie, desenha uma linha por valor dessa coluna e mostra
    a legenda — é o caso de comparar três taxas no mesmo gráfico. Sem
    ela, uma linha só, na cor primária.
    """
    if coluna_serie:
        fig = px.line(
            dados,
            x=coluna_x,
            y=coluna_y,
            color=coluna_serie,
            color_discrete_sequence=SEQUENCIA_DISCRETA,
        )
        fig.update_traces(line=dict(width=2))
    else:
        fig = px.line(
            dados,
            x=coluna_x,
            y=coluna_y,
            markers=True,
            color_discrete_sequence=[COR_PRIMARIA],
        )
        fig.update_traces(line=dict(width=3))

    fig.update_traces(
        hovertemplate="<b>%{x}</b><br>%{y:.2f}%<extra></extra>"
    )
    fig.update_xaxes(title=None)
    fig.update_yaxes(ticksuffix="%", tickformat=",.2f")

    figura = _aplicar_layout(fig, titulo)

    # _aplicar_layout desliga a legenda, que é o certo nos gráficos de
    # uma série só. Com várias, sem legenda não dá para saber qual é
    # qual.
    if coluna_serie:
        figura.update_layout(
            showlegend=True,
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=1.02,
                xanchor="left",
                x=0,
                title=None,
            ),
        )

    return figura