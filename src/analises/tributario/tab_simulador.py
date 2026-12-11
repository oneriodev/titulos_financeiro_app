"""
Aba do simulador tributário.

Esta tela não calcula nada: ela coleta o que o operador informa, entrega
ao motor e exibe o que volta. Toda a matemática vive em
src/analises/tributario/motor/, em Decimal e coberta por teste.

Os campos trabalham em percentual (17,00) porque é como o operador lê a
alíquota; a conversão para fração acontece aqui, na borda, com
Decimal(str(valor)) — nunca Decimal(float), que traria o erro binário.
"""

from decimal import Decimal
from typing import Dict, Tuple

import pandas as pd
import streamlit as st

from src.analises.tributario.modelos import (
    MODO_POR_DENTRO,
    MODO_POR_FORA,
    Opcoes,
    ParametrosTributarios,
    Regime,
    ResultadoVenda,
    regime_aliquota_unica,
)
from src.analises.tributario.motor.apuracao import apurar_de_preco_bruto
from src.analises.tributario.motor.arredondamento import (
    formatar_moeda,
    formatar_percentual,
)
from src.analises.tributario.motor.cascata import TIPO_TOTAL, montar_cascata
from src.analises.tributario.motor.edicao import aplicar_edicao
from src.analises.tributario.motor.parametros import carregar_parametros
from src.core.visualization.charts import grafico_cascata

CEM = Decimal("100")

MODO_UNICA = "Alíquota única"
MODO_POR_TRIBUTO = "Por imposto"

ROTULO_DENTRO = "Por dentro"
ROTULO_FORA = "Por fora"

AJUDA_INCIDENCIA = (
    "Por dentro: o tributo já está no preço (ICMS, PIS/COFINS). "
    "Por fora: o tributo é somado ao valor líquido (IBS, CBS)."
)


def _percentual_para_fracao(valor: float) -> Decimal:
    """
    Converte o percentual do campo em fração Decimal.

    Passa por str() de propósito: Decimal(17.0) carrega o erro binário do
    float, Decimal("17.0") é exato.
    """
    return Decimal(str(valor)) / CEM


def _fracao_para_percentual(fracao: Decimal) -> float:
    """Valor inicial do campo, em percentual."""
    return float(fracao * CEM)


# ---------------------------------------------------------------------
# Entradas
# ---------------------------------------------------------------------
def _entrada_aliquota_unica() -> Tuple[Regime, Opcoes]:
    """
    Modo em que o operador informa só a carga total.

    Atende a pergunta rápida "se a carga for X%, quanto sobra?", sem
    abrir imposto por imposto.
    """
    esquerda, direita = st.columns(2)

    with esquerda:
        carga = st.number_input(
            "Carga total (%)",
            min_value=0.00,
            max_value=99.99,
            value=26.25,
            step=0.25,
            format="%.2f",
            key="tributario_carga_unica",
        )

    with direita:
        incidencia = st.radio(
            "Incidência",
            options=[ROTULO_DENTRO, ROTULO_FORA],
            horizontal=True,
            help=AJUDA_INCIDENCIA,
            key="tributario_incidencia_unica",
        )

    modo = MODO_POR_DENTRO if incidencia == ROTULO_DENTRO else MODO_POR_FORA

    return regime_aliquota_unica(_percentual_para_fracao(carga), modo=modo), Opcoes()


def _entrada_por_imposto(
    parametros: ParametrosTributarios,
) -> Tuple[Regime, Opcoes]:
    """
    Modo em que cada tributo é ligável e tem alíquota editável.

    As alíquotas começam nos valores do tax_rates.yaml e o operador ajusta
    na tela. Nada é gravado: a edição vale para a simulação em curso.
    """
    codigos = list(parametros.regimes)

    codigo = st.selectbox(
        "Regime",
        options=codigos,
        format_func=lambda c: parametros.regime(c).nome,
        key="tributario_regime",
    )

    regime = parametros.regime(codigo)

    aliquotas: Dict[str, Decimal] = {}
    ativos: Dict[str, bool] = {}

    for tributo in regime.tributos:
        coluna_ativo, coluna_aliquota = st.columns([2, 3])

        with coluna_ativo:
            ligado = st.checkbox(
                tributo.nome,
                value=tributo.ativo,
                key=f"tributario_ativo_{codigo}_{tributo.codigo}",
            )

        with coluna_aliquota:
            percentual = st.number_input(
                f"Alíquota de {tributo.nome} (%)",
                min_value=0.00,
                max_value=99.99,
                value=_fracao_para_percentual(tributo.aliquota),
                step=0.01,
                format="%.4f",
                disabled=not ligado,
                label_visibility="collapsed",
                key=f"tributario_aliquota_{codigo}_{tributo.codigo}",
            )

        ativos[tributo.codigo] = ligado
        aliquotas[tributo.codigo] = _percentual_para_fracao(percentual)

    # A opção só aparece habilitada quando o regime tem algum tributo que
    # declara poder descontar o ICMS da base. No regime da Reforma não há.
    tem_regra_de_exclusao = any(
        tributo.base_pode_excluir_icms for tributo in regime.tributos
    )

    excluir = st.checkbox(
        "Excluir o ICMS da base do PIS/COFINS",
        value=parametros.opcoes.excluir_icms_da_base and tem_regra_de_exclusao,
        disabled=not tem_regra_de_exclusao,
        help=(
            "Tema 69 do STF. Disponível apenas para regimes cujos tributos "
            "declaram essa regra no tax_rates.yaml."
            if tem_regra_de_exclusao
            else "Este regime não tem tributo com essa regra."
        ),
        key=f"tributario_excluir_icms_{codigo}",
    )

    regime_editado = aplicar_edicao(regime, aliquotas, ativos)
    opcoes = Opcoes(excluir_icms_da_base=excluir and tem_regra_de_exclusao)

    return regime_editado, opcoes


# ---------------------------------------------------------------------
# Saídas
# ---------------------------------------------------------------------
def _mostrar_indicadores(resultado: ResultadoVenda) -> None:
    """
    Os quatro indicadores da apuração.

    Cada ajuda diz o que o número inclui: "receita líquida" aqui é
    faturamento menos tributos, e não resultado — o CMV e as despesas
    entram na análise de impacto financeiro, não nesta.
    """
    colunas = st.columns(4)

    with colunas[0]:
        st.metric(
            "Total de tributos",
            formatar_moeda(resultado.total_tributos),
            help="Soma dos tributos incidentes sobre a venda.",
        )

    with colunas[1]:
        st.metric(
            "Receita líquida",
            formatar_moeda(resultado.receita_liquida),
            help=(
                "Faturamento bruto menos os tributos. Ainda sem CMV, "
                "devoluções e despesas: não é resultado."
            ),
        )

    with colunas[2]:
        st.metric(
            "Carga efetiva",
            formatar_percentual(resultado.carga_efetiva),
            help="Tributos ÷ faturamento bruto.",
        )

    with colunas[3]:
        st.metric(
            "Imposto por R$ 100",
            formatar_moeda(resultado.imposto_por_100),
            help="Quanto de tributo existe em cada R$ 100,00 vendidos.",
        )


def _tabela_de_tributos(resultado: ResultadoVenda) -> pd.DataFrame:
    """
    Detalhe por tributo, já formatado.

    Os valores vão como texto para a tabela não reconverter Decimal em
    float e exibir casas que o cálculo não garante.
    """
    return pd.DataFrame(
        [
            {
                "Tributo": tributo.nome,
                "Alíquota": formatar_percentual(tributo.aliquota),
                "Incidência": (
                    ROTULO_DENTRO
                    if tributo.modo == MODO_POR_DENTRO
                    else ROTULO_FORA
                ),
                "Base de cálculo": formatar_moeda(tributo.base),
                "Valor": formatar_moeda(tributo.valor),
            }
            for tributo in resultado.tributos
        ]
    )


def _nota_de_equivalencia(resultado: ResultadoVenda) -> None:
    """
    Para regimes por fora, mostra o equivalente por dentro.

    É a informação que impede a leitura errada da comparação entre
    regimes: uma alíquota de 26,5% somada ao líquido pesa menos no preço
    final que 26,5% contidos nele.
    """
    if not resultado.tributos:
        return

    if resultado.tributos[0].modo != MODO_POR_FORA:
        return

    soma = sum(t.aliquota for t in resultado.tributos)

    st.caption(
        f"Alíquota somada de {formatar_percentual(soma)} por fora equivale a "
        f"{formatar_percentual(resultado.carga_efetiva)} do preço final."
    )


# ---------------------------------------------------------------------
# Aba
# ---------------------------------------------------------------------
def renderizar_aba_simulador(contexto) -> None:
    """
    Desenha o simulador.

    Recebe o ContextoAnalise por uniformidade com as outras abas, mas não
    o usa: esta análise não parte de arquivo nenhum.
    """
    try:
        parametros = carregar_parametros()
    except Exception as erro:
        st.error(
            "Não foi possível ler os parâmetros tributários "
            f"(config/tax_rates.yaml): {erro}"
        )
        return

    st.info(
        "Simulação gerencial. As alíquotas são parâmetros editáveis e não "
        "constituem orientação tributária: confirme as regras e os valores "
        "vigentes com a legislação e com o contador da empresa."
    )

    esquerda, direita = st.columns([2, 3])

    with esquerda:
        faturamento = st.number_input(
            "Faturamento bruto (R$)",
            min_value=0.00,
            value=100_000.00,
            step=1_000.00,
            format="%.2f",
            help="Preço cobrado do consumidor, com os tributos dentro.",
            key="tributario_faturamento",
        )

    with direita:
        modo_entrada = st.radio(
            "Como informar os tributos",
            options=[MODO_UNICA, MODO_POR_TRIBUTO],
            horizontal=True,
            key="tributario_modo_entrada",
        )

    st.divider()

    if modo_entrada == MODO_UNICA:
        regime, opcoes = _entrada_aliquota_unica()
    else:
        regime, opcoes = _entrada_por_imposto(parametros)

    st.divider()

    try:
        resultado = apurar_de_preco_bruto(
            Decimal(str(faturamento)), regime, opcoes
        )
    except ValueError as erro:
        # Configuração impossível (nenhum tributo ligado, soma de 100%
        # por dentro): o motor recusa e o operador precisa saber por quê.
        st.warning(str(erro))
        return

    _mostrar_indicadores(resultado)
    _nota_de_equivalencia(resultado)

    st.divider()

    grafico, detalhe = st.columns([3, 2])

    with grafico:
        passos = montar_cascata(resultado)

        # Tradução dos passos para as listas que o gráfico do núcleo
        # espera: ele não conhece os tipos do módulo tributário.
        st.plotly_chart(
            grafico_cascata(
                rotulos=[passo.rotulo for passo in passos],
                valores=[passo.valor for passo in passos],
                ancoras=[passo.tipo == TIPO_TOTAL for passo in passos],
                titulo="Do faturamento à receita líquida",
            ),
            width="stretch",
        )

    with detalhe:
        st.subheader("Detalhe por tributo")
        st.dataframe(
            _tabela_de_tributos(resultado),
            width="stretch",
            hide_index=True,
        )

    st.caption(
        f"Parâmetros de {parametros.atualizado_em} — {parametros.fonte}"
    )