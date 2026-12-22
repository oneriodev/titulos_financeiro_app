"""
Aba de juros da Análise de Mercado.

Só desenha. A decisão entre cache e fonte está em coleta.py, os
cálculos em indicadores.py e a leitura da API em fontes/bcb_sgs.py —
todos sem Streamlit e com teste.

Esta é a primeira análise do app que não parte de arquivo: não há
upload, não há dado da empresa e nada sai nas consultas. Só entra
informação pública.
"""

from datetime import date, timedelta

import pandas as pd
import streamlit as st

from src.analises.mercado.cache import CacheDeSeries
from src.analises.mercado.coleta import ResultadoColeta, obter_serie
from src.analises.mercado.fontes.bcb_sgs import buscar_serie
from src.analises.mercado.indicadores import pontos_da_janela, resumir
from src.analises.mercado.parametros import (
    IndicadorConfig,
    carregar_parametros,
)
from src.core.visualization.charts import grafico_linha_percentual

# Janela de consulta. 400 dias cobre os 12 meses da média com folga para
# feriados e fins de semana, e fica muito abaixo do limite de 10 anos
# que a API impõe desde março de 2025.
DIAS_DA_CONSULTA = 400

AVISO_FIXO = (
    "Informação de mercado; **não é previsão de vendas**. Os dados vêm "
    "de fontes públicas de terceiros, podem ter defasagem ou revisão, e "
    "não constituem recomendação de investimento."
)

ROTULO_PERIODICIDADE = {
    "diaria": "diária",
    "mensal": "mensal",
    "trimestral": "trimestral",
}

COLUNA_DATA = "Data"
COLUNA_INDICADOR = "Indicador"
COLUNA_VALOR = "Valor"


@st.cache_resource
def _cache_de_series() -> CacheDeSeries:
    """
    Instância única do cache, compartilhada pelas sessões do processo.

    O st.cache_resource serve só para segurar o objeto; a validade e o
    último valor conhecido são responsabilidade do próprio cache, que
    não depende de Streamlit.
    """
    return CacheDeSeries()


def _buscador(config: IndicadorConfig):
    """
    Amarra a configuração ao cliente da fonte.

    Hoje só há SGS. Quando o IBGE entrar, é aqui que a escolha do
    cliente acontece — e nada em coleta.py precisa mudar, porque ela
    recebe o buscador pronto.
    """
    fim = date.today()
    inicio = fim - timedelta(days=DIAS_DA_CONSULTA)

    return buscar_serie(
        codigo_sgs=config.codigo_sgs,
        inicio=inicio,
        fim=fim,
        codigo=config.codigo,
        nome=config.nome,
        unidade=config.unidade,
        periodicidade=config.periodicidade,
    )


def _formatar_taxa(valor) -> str:
    """
    Percentual com vírgula decimal.

    Não reaproveita o formatar_percentual do módulo tributário: lá o
    valor chega como fração (0,2625 para 26,25%), aqui já vem em
    percentual (13,65). Usar aquele multiplicaria por 100 de novo.
    """
    return f"{valor:,.2f}%".replace(",", "X").replace(".", ",").replace("X", ".")


def _cartao(config: IndicadorConfig, resultado: ResultadoColeta) -> None:
    """Um indicador: valor atual e comparação com a média de 12 meses."""
    if not resultado.tem_dado:
        st.metric(config.nome, "—")
        st.caption("Indisponível no momento.")
        return

    resumo = resumir(resultado.serie)

    if resumo is None:
        st.metric(config.nome, "—")
        st.caption("A fonte respondeu sem valores no período.")
        return

    # delta_color desligado de propósito: verde e vermelho
    # classificariam o movimento como bom ou ruim, e esta aba não
    # interpreta — só informa.
    st.metric(
        config.nome,
        _formatar_taxa(resumo.atual),
        delta=f"{resumo.diferenca_em_pontos:+.2f} p.p. vs média 12m",
        delta_color="off",
        help=config.observacao or None,
    )

    st.caption(
        f"Referência {resumo.referencia:%d/%m/%Y} · "
        f"{ROTULO_PERIODICIDADE.get(config.periodicidade, config.periodicidade)}"
    )

    if resultado.esta_desatualizada:
        st.warning(
            "Não foi possível atualizar agora. Mostrando o último valor "
            f"obtido em {resultado.guardada_em:%d/%m/%Y %H:%M} (UTC).",
            icon="⚠️",
        )


def _serie_para_grafico(
    config: IndicadorConfig, resultado: ResultadoColeta
) -> list:
    """
    Linhas do gráfico para um indicador, dentro da janela de 12 meses.

    Converte para float aqui, na borda: o Plotly não plota Decimal.
    """
    if not resultado.tem_dado:
        return []

    return [
        {
            COLUNA_DATA: ponto.data,
            COLUNA_INDICADOR: config.nome,
            COLUNA_VALOR: float(ponto.valor),
        }
        for ponto in pontos_da_janela(resultado.serie)
    ]


def _grafico(linhas: list) -> None:
    if not linhas:
        return

    st.plotly_chart(
        grafico_linha_percentual(
            pd.DataFrame(linhas),
            coluna_x=COLUNA_DATA,
            coluna_y=COLUNA_VALOR,
            titulo="Juros nos últimos 12 meses",
            coluna_serie=COLUNA_INDICADOR,
        ),
        width="stretch",
    )


def renderizar_aba_juros(contexto) -> None:
    """
    Desenha o bloco de juros.

    Recebe o ContextoAnalise por uniformidade com as outras abas, mas
    não o usa: esta análise não parte de arquivo nenhum.
    """
    try:
        parametros = carregar_parametros()
    except Exception as erro:
        st.error(
            "Não foi possível ler os indicadores de mercado "
            f"(config/mercado.yaml): {erro}"
        )
        return

    st.info(AVISO_FIXO)

    ativos = parametros.ativos
    if not ativos:
        st.caption(
            "Nenhum indicador ativo no config/mercado.yaml. Confira os "
            "códigos das séries antes de ativá-los."
        )
        return

    cache = _cache_de_series()

    if st.button("Atualizar agora", key="mercado_atualizar"):
        cache.limpar()
        st.rerun()

    resultados = {}
    for config in ativos:
        try:
            resultados[config.codigo] = obter_serie(
                config, cache, _buscador
            )
        except Exception:
            # Falha não prevista: a aba nunca derruba o app, que é regra
            # do projeto para esta análise.
            resultados[config.codigo] = ResultadoColeta(
                serie=None,
                origem="fonte",
                erro="Falha inesperada ao consultar a fonte.",
            )

    colunas = st.columns(len(ativos))
    for coluna, config in zip(colunas, ativos, strict=True):
        with coluna:
            _cartao(config, resultados[config.codigo])

    st.divider()

    linhas = []
    for config in ativos:
        linhas.extend(_serie_para_grafico(config, resultados[config.codigo]))

    _grafico(linhas)

    consultadas = [
        r.serie.consultada_em
        for r in resultados.values()
        if r.tem_dado
    ]

    if consultadas:
        st.caption(
            f"Fonte: {ativos[0].fonte}. Consulta mais recente em "
            f"{max(consultadas):%d/%m/%Y %H:%M} (UTC). "
            f"Os dados são reaproveitados por até "
            f"{ativos[0].cache_horas}h; use **Atualizar agora** para "
            "forçar nova consulta."
        )