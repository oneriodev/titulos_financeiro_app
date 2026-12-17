"""
Ponto de entrada da aplicação.
Execução: streamlit run app.py

O app.py não conhece nenhuma análise em particular: ele lê a declaração
do registro (fontes, abas e preparo) e monta a tela a partir dela. Para
acrescentar uma análise, declara-se no registro — este arquivo não muda.
"""

import pandas as pd
import streamlit as st

from config.settings import APP_ICON, APP_TITLE, LAYOUT, SUBTITULO
from src.analises.registro import (
    ANALISES,
    Analise,
    ContextoAnalise,
    sugerir_analise,
)
from src.core.extraction.file_reader import ler_arquivo
from src.core.layout import Layout
from src.core.persistencia.sessao import configurar_banco
from src.core.processing.cleaning import limpar_dados
from src.core.processing.filters import aplicar_filtros
from src.core.processing.schema import validar_colunas
from src.core.ui.auth import exigir_login, renderizar_usuario
from src.core.ui.components import formatar_inteiro
from src.core.ui.sidebar import (
    renderizar_filtros,
    renderizar_sidebar,
    selecionar_analise,
)

st.set_page_config(page_title=APP_TITLE, page_icon=APP_ICON, layout=LAYOUT)


@st.cache_data(show_spinner="Processando arquivo...")
def carregar_dados(arquivo, layout: Layout) -> pd.DataFrame:
    """Lê e trata o arquivo conforme o layout. O cache considera os dois."""
    bruto = ler_arquivo(arquivo)
    return limpar_dados(bruto, layout)


def renderizar_abas(analise: Analise, contexto: ContextoAnalise) -> None:
    """
    Monta as abas declaradas pela análise, na ordem declarada.

    Um único laço atende qualquer análise, de qualquer quantidade de
    abas: é o que substitui o encadeamento de if por nome de análise.
    """
    containers = st.tabs([aba.rotulo for aba in analise.abas])

    for aba, container in zip(analise.abas, containers, strict=True):
        with container:
            aba.renderizar(contexto)


def _executar_analise_sem_arquivo(analise: Analise) -> None:
    """
    Análises que não importam nada: o operador informa os dados na tela.

    É o caso do simulador tributário. Sem fonte, não há upload, não há
    validação de colunas e não há filtros de período ou empresa.
    """
    contexto = ContextoAnalise(
        analise=analise,
        dados=pd.DataFrame(),
        dados_completos=pd.DataFrame(),
    )
    renderizar_abas(analise, contexto)


def _executar_analise_de_arquivo(analise: Analise) -> None:
    """Análises que partem de um relatório exportado do ERP."""
    if len(analise.fontes) > 1:
        st.error(
            f"A análise **{analise.nome}** usa "
            f"{len(analise.fontes)} arquivos, e o fluxo de múltiplas "
            "fontes ainda não foi implementado."
        )
        return

    fonte = analise.fonte_unica

    arquivo = renderizar_sidebar()

    if arquivo is None:
        st.info(
            f"⬅️ Importe o {fonte.rotulo.lower()} na barra lateral "
            "para iniciar a análise."
        )
        return

    try:
        dados = carregar_dados(arquivo, fonte.layout)
    except Exception as erro:
        st.error(f"Falha ao processar o arquivo: {erro}")
        return

    valido, faltantes = validar_colunas(dados, fonte.layout.obrigatorias)
    if not valido:
        sugestao = sugerir_analise(dados)
        if sugestao and sugestao != analise.nome:
            st.error(
                f"Este arquivo parece ser o relatório de **{sugestao}**, "
                f"mas a análise selecionada é **{analise.nome}**. "
                "Troque a análise na barra lateral ou importe o outro arquivo."
            )
        else:
            st.error(f"Colunas obrigatórias ausentes: {', '.join(faltantes)}")
        return

    # A data de corte é obtida antes dos filtros e uma única vez: se fosse
    # recalculada depois, um filtro que escondesse os títulos atrasados
    # mudaria a data de referência da análise inteira.
    data_corte = None
    if analise.calcular_data_corte is not None:
        data_corte = analise.calcular_data_corte(dados)

    if analise.preparo is not None:
        dados = analise.preparo(dados, data_corte)

    coluna_data = fonte.layout.data_referencia
    filtros = renderizar_filtros(dados, arquivo.name, coluna_data)
    dados_filtrados = aplicar_filtros(dados, filtros, coluna_data)

    if filtros.quantidade_ativos:
        st.caption(
            f"🔎 {filtros.quantidade_ativos} filtro(s) ativo(s) — exibindo "
            f"**{formatar_inteiro(len(dados_filtrados))}** de "
            f"{formatar_inteiro(len(dados))} títulos."
        )

    if dados_filtrados.empty:
        st.warning("Nenhum título atende aos filtros selecionados.")
        return

    contexto = ContextoAnalise(
        analise=analise,
        dados=dados_filtrados,
        dados_completos=dados,
        data_corte=data_corte,
        nome_arquivo=arquivo.name,
    )

    renderizar_abas(analise, contexto)


def _configurar_banco() -> None:
    """
    Aponta a persistência para o banco dos secrets, quando houver.

    Fica no app.py porque é aqui que o Streamlit pode ser importado: o
    src/core/persistencia/ é núcleo e não conhece st.secrets.

    Sem a seção [banco], a persistência cai no SQLite local. É o que
    mantém o teste na máquina do desenvolvedor separado do histórico que
    os gestores veem em produção.
    """
    try:
        url = st.secrets["banco"]["url"]
    except Exception:
        # Ausência da seção é o caso normal do ambiente local; não é erro
        # e não deve aparecer na tela.
        url = None

    configurar_banco(url)


def main() -> None:
    # Antes do login de propósito: a tela de login já é uma passada do
    # Streamlit, e qualquer coisa que tocasse o banco nela pegaria o
    # SQLite em vez do banco configurado.
    _configurar_banco()

    if not exigir_login():
        return

    renderizar_usuario()

    st.title(f"{APP_ICON} {APP_TITLE}")
    st.caption(SUBTITULO)

    analise = ANALISES[selecionar_analise(list(ANALISES))]

    if analise.usa_arquivo:
        _executar_analise_de_arquivo(analise)
    else:
        _executar_analise_sem_arquivo(analise)


if __name__ == "__main__":
    main()