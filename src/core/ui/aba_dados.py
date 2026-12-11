"""
Aba Dados, compartilhada por todas as análises de arquivo.

Estava escrita dentro do app.py, fora do if/else que escolhia as abas —
o que amarrava a aba a existir sempre, e dependia de a variável da aba
ter sido criada em um dos ramos. Como módulo do núcleo, passa a ser
declarada por cada análise que quiser mostrá-la, igual às outras.
"""

import pandas as pd
import streamlit as st

from src.core.ui.components import formatar_inteiro
from src.core.ui.exportacao import renderizar_exportacao

ALTURA_TABELA = 500


def _configuracao_de_datas(df: pd.DataFrame) -> dict:
    """
    Exibe as datas sem o horário, preservando os tipos.

    A formatação fica só na exibição: converter a coluna para texto
    quebraria os filtros e os cálculos, que dependem de datetime.
    """
    return {
        coluna: st.column_config.DateColumn(coluna, format="DD/MM/YYYY")
        for coluna in df.columns
        if pd.api.types.is_datetime64_any_dtype(df[coluna])
    }


def renderizar_aba_dados(contexto) -> None:
    """
    Mostra a base tratada e oferece a exportação.

    Recebe o ContextoAnalise inteiro, e não só o DataFrame, porque a
    exportação precisa do identificador da análise para nomear o arquivo.
    """
    dados = contexto.dados

    st.write(
        f"**{formatar_inteiro(len(dados))} registros** e "
        f"{dados.shape[1]} colunas."
    )

    st.dataframe(
        dados,
        column_config=_configuracao_de_datas(dados),
        width="stretch",
        height=ALTURA_TABELA,
    )

    # Exporta exatamente o conjunto de dados filtrado que está na tela.
    renderizar_exportacao(dados, contexto.analise.identificador)