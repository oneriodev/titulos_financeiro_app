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
    BASE_FOLHA,
    BASE_RESULTADO,
    MODO_POR_DENTRO,
    MODO_POR_FORA,
    ROTULOS_DE_BASE,
    BasesDoPeriodo,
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
from src.analises.tributario.motor.consolidacao import consolidar
from src.analises.tributario.motor.creditos import apurar_creditos
from src.analises.tributario.motor.edicao import aplicar_edicao
from src.analises.tributario.motor.encargos import apurar_encargos
from src.analises.tributario.motor.parametros import carregar_parametros
from src.analises.tributario.persistencia.repositorio import (
    carregar_cenario,
    excluir_cenario,
    garantir_banco,
    listar_cenarios,
    salvar_cenario,
)
from src.core.persistencia.sessao import armazenamento_persistente
from src.core.ui.auth import usuario_logado
from src.core.visualization.charts import (
    grafico_barras_vertical,
    grafico_cascata,
)

CEM = Decimal("100")

MODO_UNICA = "Alíquota única"
MODO_POR_TRIBUTO = "Por imposto"

ROTULO_DENTRO = "Por dentro"
ROTULO_FORA = "Por fora"

AJUDA_INCIDENCIA = (
    "Por dentro: o tributo já está no preço (ICMS, PIS/COFINS). "
    "Por fora: o tributo é somado ao valor líquido (IBS, CBS)."
)

# Código que regime_aliquota_unica produz. Lido do próprio motor em vez
# de repetido como string aqui: se o motor mudar o código, esta constante
# acompanha sozinha em vez de divergir em silêncio.
CODIGO_ALIQUOTA_UNICA = regime_aliquota_unica(
    Decimal("0.1"), modo=MODO_POR_DENTRO
).codigo

# Onde o aviso de carregar/excluir espera até poder ser desenhado.
# Callback não desenha nada, então a mensagem atravessa a passada aqui.
CHAVE_AVISO = "tributario_aviso_cenario"

# Rótulos do gráfico de composição. Diferentes de ROTULOS_DE_BASE de
# propósito: lá o nome é da base ("Faturamento"), aqui é do tributo que
# incide sobre ela. Uma barra de R$ 26.250 escrita "Faturamento" seria
# lida como se o faturamento fosse 26.250.
ROTULOS_DE_COMPOSICAO = {
    "venda": "Sobre a venda",
    BASE_FOLHA: "Sobre a folha",
    BASE_RESULTADO: "Sobre o lucro",
}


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
# Cenários salvos
# ---------------------------------------------------------------------
def _chaves_do_payload(payload: dict) -> dict:
    """
    Traduz um cenário salvo nas chaves de widget da tela.

    O modo de entrada é deduzido do código do regime: o modo de alíquota
    única sempre produz CODIGO_ALIQUOTA_UNICA.

    Lê a seção 'periodo' com .get: cenário gravado na versão 1 não a tem,
    e precisa continuar abrindo. O que falta vira zero.

    Chave de widget que não existe na tela no momento — a de compras no
    modo de alíquota única, por exemplo — é escrita e simplesmente
    ignorada pelo Streamlit. É o comportamento desejado: o cenário
    antigo carrega o que ainda faz sentido, em vez de falhar inteiro.
    """
    regime = payload["regime"]
    codigo = regime["codigo"]

    chaves: dict = {
        "tributario_faturamento": float(
            Decimal(payload["resultado"]["preco_bruto"])
        ),
    }

    periodo = payload.get("periodo") or {}
    if periodo:
        chaves["tributario_base_compras"] = float(
            Decimal(periodo.get("compras_com_credito", "0"))
        )
        chaves["tributario_base_folha"] = float(
            Decimal(periodo.get("folha", "0"))
        )
        chaves["tributario_base_resultado"] = float(
            Decimal(periodo.get("lucro_tributavel", "0"))
        )

    if codigo == CODIGO_ALIQUOTA_UNICA:
        tributo = regime["tributos"][0]
        chaves["tributario_modo_entrada"] = MODO_UNICA
        chaves["tributario_carga_unica"] = _fracao_para_percentual(
            Decimal(tributo["aliquota"])
        )
        chaves["tributario_incidencia_unica"] = (
            ROTULO_DENTRO
            if tributo["modo"] == MODO_POR_DENTRO
            else ROTULO_FORA
        )
        return chaves

    chaves["tributario_modo_entrada"] = MODO_POR_TRIBUTO
    chaves["tributario_regime"] = codigo
    chaves[f"tributario_excluir_icms_{codigo}"] = bool(
        payload["opcoes"]["excluir_icms_da_base"]
    )

    for tributo in regime["tributos"]:
        sufixo = f"{codigo}_{tributo['codigo']}"
        chaves[f"tributario_ativo_{sufixo}"] = bool(tributo["ativo"])
        chaves[f"tributario_aliquota_{sufixo}"] = _fracao_para_percentual(
            Decimal(tributo["aliquota"])
        )

    return chaves


def _avisar(tipo: str, texto: str) -> None:
    """Guarda o aviso para ser desenhado na passada seguinte."""
    st.session_state[CHAVE_AVISO] = (tipo, texto)


def _mostrar_aviso() -> None:
    """Desenha e consome o aviso deixado por um callback."""
    tipo, texto = st.session_state.pop(CHAVE_AVISO, (None, None))

    if tipo == "ok":
        st.success(texto)
    elif tipo == "aviso":
        st.warning(texto)
    elif tipo == "erro":
        st.error(texto)


def _callback_carregar(id_cenario: int) -> None:
    """
    Repõe os campos a partir de um cenário salvo.

    Roda como on_click de propósito: o Streamlit executa o callback antes
    de instanciar os widgets da próxima passada, e essa é a única janela
    em que dá para escrever na chave de um widget. Fora dela a atribuição
    levanta StreamlitWidgetAlreadyInstantiatedError — porque esta seção
    fica no fim da tela, depois de todos os campos já desenhados.

    Também não desenha nada nem chama st.rerun: callback não pode fazer
    as duas coisas, e o Streamlit já refaz a tela sozinho ao terminar.
    """
    try:
        carregado = carregar_cenario(id_cenario)
    except Exception:
        _avisar("erro", "Não foi possível abrir o cenário.")
        return

    if carregado is None:
        _avisar("aviso", "Esse cenário não existe mais.")
        return

    resumo, payload = carregado

    for chave, valor in _chaves_do_payload(payload).items():
        st.session_state[chave] = valor

    _avisar("ok", f"Cenário '{resumo.nome}' carregado.")


def _callback_excluir(id_cenario: int) -> None:
    """
    Apaga o cenário selecionado.

    Limpa a chave do selectbox porque o item escolhido deixa de existir
    na lista de opções depois da exclusão, e o Streamlit reclamaria de
    uma seleção que não está mais entre as opções.
    """
    try:
        apagou = excluir_cenario(id_cenario)
    except Exception:
        _avisar("erro", "Não foi possível excluir o cenário.")
        return

    st.session_state["tributario_confirmar_exclusao"] = False
    st.session_state.pop("tributario_cenario_escolhido", None)

    if apagou:
        _avisar("ok", "Cenário excluído.")
    else:
        _avisar("aviso", "Esse cenário já tinha sido excluído.")


def _formulario_salvar(
    regime: Regime,
    resultado: ResultadoVenda,
    opcoes: Opcoes,
    periodo: BasesDoPeriodo,
    encargos: tuple,
) -> None:
    """
    Grava o cenário em exibição.

    Guarda o regime e os encargos como estão na tela, com as alíquotas
    que o operador editou — não as do tax_rates.yaml de amanhã.
    """
    with st.form("tributario_salvar_cenario"):
        nome = st.text_input(
            "Nome do cenário",
            max_chars=120,
            placeholder="Base dezembro/2026",
        )
        observacao = st.text_area(
            "Observação (opcional)",
            max_chars=500,
            height=80,
        )
        gravar = st.form_submit_button("Salvar cenário", width="stretch")

    if not gravar:
        return

    usuario = usuario_logado()
    if not usuario:
        st.error("Sessão sem usuário identificado. Entre novamente.")
        return

    try:
        salvar_cenario(
            nome,
            usuario,
            regime,
            resultado,
            opcoes,
            observacao,
            periodo=periodo,
            encargos=encargos,
        )
    except ValueError as erro:
        # Erro de preenchimento: a mensagem do repositório não contém
        # valor nem nome, só a regra que não foi atendida.
        st.warning(str(erro))
        return
    except Exception:
        # Falha de banco: mensagem genérica de propósito, para não expor
        # caminho de arquivo nem detalhe de conexão na tela.
        st.error("Não foi possível salvar o cenário.")
        return

    st.success("Cenário salvo.")


def _lista_de_cenarios() -> None:
    """Histórico, com carregar e excluir."""
    try:
        cenarios = listar_cenarios()
    except Exception:
        st.error("Não foi possível ler os cenários salvos.")
        return

    if not cenarios:
        st.caption("Nenhum cenário salvo ainda.")
        return

    escolhido = st.selectbox(
        "Histórico",
        options=cenarios,
        format_func=lambda c: (
            f"{c.criado_em:%d/%m/%Y %H:%M} — {c.nome} ({c.criado_por})"
        ),
        key="tributario_cenario_escolhido",
    )

    st.caption(
        f"Tributos {formatar_moeda(escolhido.total_tributos)} · "
        f"carga {formatar_percentual(escolhido.carga_efetiva)}"
    )
    if escolhido.observacao:
        st.caption(escolhido.observacao)

    coluna_abrir, coluna_apagar = st.columns(2)

    with coluna_abrir:
        # O trabalho acontece no callback, não aqui: ver _callback_carregar.
        st.button(
            "Carregar",
            width="stretch",
            key="tributario_botao_carregar",
            on_click=_callback_carregar,
            args=(escolhido.id,),
        )

    with coluna_apagar:
        # A confirmação existe porque o item selecionado muda de posição
        # quando outro cenário é salvo; excluir com um clique só é como
        # se perde registro sem querer.
        confirmado = st.checkbox(
            "Confirmar",
            key="tributario_confirmar_exclusao",
        )
        st.button(
            "Excluir",
            width="stretch",
            disabled=not confirmado,
            key="tributario_botao_excluir",
            on_click=_callback_excluir,
            args=(escolhido.id,),
        )


def _secao_cenarios(
    regime: Regime,
    resultado: ResultadoVenda,
    opcoes: Opcoes,
    periodo: BasesDoPeriodo,
    encargos: tuple,
) -> None:
    """Bloco de salvar e reabrir cenários."""
    st.subheader("Cenários salvos")

    _mostrar_aviso()

    if not armazenamento_persistente():
        st.warning(
            "Este ambiente não guarda arquivos entre reinícios: o que for "
            "salvo aqui some no próximo deploy ou reinício do app. Use o "
            "histórico apenas dentro desta sessão."
        )

    try:
        garantir_banco()
    except Exception:
        st.error("Não foi possível abrir o banco de cenários.")
        return

    coluna_salvar, coluna_historico = st.columns(2)

    with coluna_salvar:
        _formulario_salvar(regime, resultado, opcoes, periodo, encargos)

    with coluna_historico:
        _lista_de_cenarios()


# ---------------------------------------------------------------------
# Impacto no caixa: débito, crédito e encargos
# ---------------------------------------------------------------------
def _entradas_do_periodo(tem_credito: bool) -> BasesDoPeriodo:
    """
    As bases que o operador informa para o período.

    Devolve o mesmo objeto que o repositório grava, para o dado
    atravessar a tela sem conversão no meio — uma conversão a menos é
    uma chance a menos de trocar folha por lucro no caminho.

    O lucro é digitado, nunca deduzido do faturamento: ele depende de
    CMV e despesas, que o app ainda não tem.

    O campo de compras só aparece quando o regime tem tributo que
    declara gerar crédito. No modo de alíquota única não há — e um campo
    que não produz efeito confunde mais do que ajuda.
    """
    if tem_credito:
        coluna_compras, coluna_folha, coluna_lucro = st.columns(3)
    else:
        coluna_compras = None
        coluna_folha, coluna_lucro = st.columns(2)

    compras = 0.00

    if coluna_compras is not None:
        with coluna_compras:
            compras = st.number_input(
                "Compras com direito a crédito (R$)",
                min_value=0.00,
                value=0.00,
                step=1_000.00,
                format="%.2f",
                help=(
                    "Compras do período que geram crédito — não o total "
                    "comprado. Cesta básica com alíquota zero, "
                    "monofásicos e fornecedor do Simples não geram "
                    "crédito cheio."
                ),
                key="tributario_base_compras",
            )

    with coluna_folha:
        folha = st.number_input(
            "Folha de pagamento (R$)",
            min_value=0.00,
            value=0.00,
            step=1_000.00,
            format="%.2f",
            help=(
                "Total da folha no período, base do INSS patronal, RAT, "
                "Terceiros e FGTS."
            ),
            key="tributario_base_folha",
        )

    with coluna_lucro:
        lucro = st.number_input(
            "Lucro tributável (R$)",
            min_value=0.00,
            value=0.00,
            step=1_000.00,
            format="%.2f",
            help=(
                "Informado pelo operador, não deduzido do faturamento: "
                "depende de CMV e despesas, que esta tela não tem. "
                "Prejuízo no período é base zero."
            ),
            key="tributario_base_resultado",
        )

    return BasesDoPeriodo(
        compras_com_credito=Decimal(str(compras)),
        folha=Decimal(str(folha)),
        lucro_tributavel=Decimal(str(lucro)),
    )


def _tabela_de_creditos(creditos) -> list:
    """Detalhe do crédito por tributo."""
    return [
        {
            "Tributo": credito.nome,
            "Compras com crédito": formatar_moeda(credito.base_valor),
            "Alíquota": formatar_percentual(credito.aliquota),
            "Crédito": formatar_moeda(credito.valor),
        }
        for credito in creditos
    ]


def _tabela_de_encargos(encargos) -> list:
    """
    Detalhe por encargo, já formatado.

    O adicional aparece em coluna própria: um IRPJ exibido como número
    único esconde que parte dele vem da faixa.
    """
    return [
        {
            "Tributo": encargo.nome,
            "Base": ROTULOS_DE_BASE.get(encargo.base, encargo.base),
            "Valor da base": formatar_moeda(encargo.base_valor),
            "Alíquota": formatar_percentual(encargo.aliquota),
            "Adicional": formatar_moeda(encargo.valor_adicional),
            "Valor": formatar_moeda(encargo.valor),
            "Observação": encargo.observacao,
        }
        for encargo in encargos
    ]


def _indicadores_consolidados(impacto) -> None:
    """
    O retrato das três pontas: débito, crédito e encargos.

    Em duas linhas de propósito. A primeira é a conta da venda, que
    termina no saldo a recolher; a segunda é o desembolso do período.
    Numa linha só, o leitor somaria débito com encargos e chegaria a um
    total que não sai do caixa.

    O "peso sobre o faturamento" é o indicador delicado: ele divide
    tributo de folha por faturamento, o que mistura bases. A ajuda diz,
    com todas as letras, que não é alíquota.
    """
    primeira = st.columns(3)

    with primeira[0]:
        st.metric(
            "Débito da venda",
            formatar_moeda(impacto.total_venda),
            help="Tributos incidentes sobre o faturamento, antes do crédito.",
        )

    with primeira[1]:
        st.metric(
            "Crédito das compras",
            formatar_moeda(impacto.total_creditos),
            help=(
                "Crédito das compras do período, calculado com a alíquota "
                "deste regime. Aproximação: o crédito real é o destacado "
                "na nota do fornecedor."
            ),
        )

    with primeira[2]:
        st.metric(
            "Saldo a recolher",
            formatar_moeda(impacto.saldo_venda_a_recolher),
            help="Débito menos crédito. Nunca fica negativo.",
        )

    segunda = st.columns(3)

    with segunda[0]:
        st.metric(
            "Folha e resultado",
            formatar_moeda(impacto.total_encargos),
            help="Tributos sobre a folha de pagamento e sobre o lucro.",
        )

    with segunda[1]:
        st.metric(
            "Desembolso total",
            formatar_moeda(impacto.total_geral),
            help=(
                "O que efetivamente sai do caixa: saldo a recolher mais "
                "os encargos."
            ),
        )

    with segunda[2]:
        st.metric(
            "Peso sobre o faturamento",
            formatar_percentual(impacto.peso_sobre_faturamento),
            help=(
                "Desembolso ÷ faturamento. NÃO é alíquota e não se "
                "compara com a de um regime: o numerador inclui tributos "
                "que não incidem sobre a venda e desconta crédito de "
                "compras. Serve para dimensionar o consumo de caixa."
            ),
        )

    if impacto.saldo_credor > 0:
        st.info(
            f"O crédito superou o débito em "
            f"{formatar_moeda(impacto.saldo_credor)}. Isso **não** é "
            "dinheiro a receber: é saldo credor, abatido no período "
            "seguinte. O desembolso da venda neste período é zero."
        )


def _grafico_de_composicao(impacto) -> None:
    """Quanto cada família pesa no desembolso."""
    totais = impacto.totais_por_base

    dados = pd.DataFrame(
        {
            "Família": [
                ROTULOS_DE_COMPOSICAO.get(base, base) for base in totais
            ],
            "Total": [float(valor) for valor in totais.values()],
        }
    )

    st.plotly_chart(
        grafico_barras_vertical(
            dados,
            coluna_categoria="Família",
            titulo="Desembolso por base de incidência",
        ),
        width="stretch",
    )


def _secao_impacto(
    parametros: ParametrosTributarios,
    regime: Regime,
    resultado: ResultadoVenda,
) -> tuple:
    """
    Bloco do impacto no caixa: crédito das compras e encargos.

    Devolve o período informado e os encargos configurados para a seção
    de cenários gravá-los junto. Devolve em todos os caminhos, inclusive
    nas saídas antecipadas: quem chama não precisa saber se a seção
    chegou a desenhar alguma coisa.
    """
    encargos_configurados = parametros.encargos_ativos
    tem_credito = any(t.gera_credito for t in regime.ativos)

    if not encargos_configurados and not tem_credito:
        return BasesDoPeriodo(), ()

    st.subheader("Impacto no caixa")
    st.caption(
        "O que sai do caixa não é o débito da venda: é o débito menos o "
        "crédito das compras, mais os tributos sobre folha e resultado — "
        "que não incidem no preço, mas saem do mesmo caixa."
    )

    if not tem_credito:
        st.caption(
            "O modo de alíquota única não abre crédito: ele tem um "
            "tributo sintético só. Use o modo **Por imposto** para "
            "simular o crédito das compras."
        )

    periodo = _entradas_do_periodo(tem_credito)

    if periodo.vazio:
        st.caption(
            "Informe compras, folha e/ou lucro tributável para ver o "
            "desembolso do período."
        )
        return periodo, encargos_configurados

    try:
        creditos = apurar_creditos(regime, periodo.compras_com_credito)
        encargos = apurar_encargos(
            encargos_configurados,
            {
                BASE_FOLHA: periodo.folha,
                BASE_RESULTADO: periodo.lucro_tributavel,
            },
        )
    except ValueError as erro:
        st.warning(str(erro))
        return periodo, encargos_configurados

    impacto = consolidar(resultado, encargos, creditos)

    st.divider()
    _indicadores_consolidados(impacto)

    st.divider()

    grafico, detalhe = st.columns([2, 3])

    with grafico:
        _grafico_de_composicao(impacto)

    with detalhe:
        if creditos:
            st.subheader("Crédito das compras")
            st.dataframe(
                _tabela_de_creditos(creditos),
                width="stretch",
                hide_index=True,
            )

        if encargos:
            st.subheader("Detalhe por encargo")
            st.dataframe(
                _tabela_de_encargos(encargos),
                width="stretch",
                hide_index=True,
            )

    st.caption(
        "Confirme com o contador da empresa a alíquota do RAT (CNAE e FAP "
        "do ano), o código FPAS que define a contribuição a Terceiros, e "
        "se o IRPJ é apurado por mês ou por trimestre — isso muda o "
        "limite do adicional."
    )

    return periodo, encargos_configurados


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

    st.divider()
    periodo, encargos_configurados = _secao_impacto(
        parametros, regime, resultado
    )

    st.divider()
    _secao_cenarios(
        regime, resultado, opcoes, periodo, encargos_configurados
    )

    st.caption(
        f"Parâmetros de {parametros.atualizado_em} — {parametros.fonte}"
    )