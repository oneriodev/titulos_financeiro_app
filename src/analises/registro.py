"""
Registro das análises disponíveis.

Cada análise se declara aqui: as fontes de dados que precisa, as abas que
mostra e como preparar os dados. O app.py monta a tela a partir dessa
declaração e não conhece nenhuma análise em particular — foi o que
permitiu tirar de lá o `if analise.nome == QUITADOS ... else`, que não
escalava para a terceira análise.

Uma análise pode ter zero fontes. É o caso do simulador tributário, em
que o operador digita o faturamento e as alíquotas, e da Análise de
Mercado, que só consulta APIs públicas. O fluxo de upload e os filtros
só aparecem para quem declara fonte.
"""

from dataclasses import dataclass
from typing import Callable, Dict, Optional, Tuple

import pandas as pd

from src.analises.abertos.layout import LAYOUT_ABERTOS
from src.analises.abertos.preparo import obter_data_corte, preparar_abertos
from src.analises.abertos.tab_resumo import renderizar_aba_resumo
from src.analises.abertos.tab_vencimentos import renderizar_aba_vencimentos
from src.analises.mercado.tab_juros import renderizar_aba_juros
from src.analises.quitados.layout import LAYOUT_QUITADOS
from src.analises.quitados.tab_cartoes import renderizar_aba_cartoes
from src.analises.quitados.tab_metricas import renderizar_aba_metricas
from src.analises.tributario.tab_historico import renderizar_aba_historico
from src.analises.tributario.tab_simulador import renderizar_aba_simulador
from src.core.layout import Layout
from src.core.ui.aba_dados import renderizar_aba_dados

QUITADOS = "Títulos Quitados"
ABERTOS = "Títulos Abertos"
SIMULADOR = "Simulador Tributário"
MERCADO = "Análise de Mercado"


# ---------------------------------------------------------------------
# Peças da declaração
# ---------------------------------------------------------------------
@dataclass(frozen=True)
class Fonte:
    """
    Um arquivo que a análise importa.

    A assinatura lista colunas que só existem neste relatório, com o nome
    original do ERP. Serve para avisar o operador quando ele importa o
    arquivo de outra análise: como a renomeação da análise errada não
    encontra as colunas, os nomes originais permanecem e permitem
    reconhecer o relatório.
    """

    chave: str
    rotulo: str
    layout: Layout
    assinatura: Tuple[str, ...] = ()


@dataclass(frozen=True)
class ContextoAnalise:
    """
    Tudo o que uma aba pode precisar para se desenhar.

    Existe para que a assinatura das abas seja sempre a mesma e o app.py
    possa chamá-las em laço. Sem isso, montar as abas a partir de uma
    declaração exigiria o app.py saber de antemão quais argumentos cada
    aba espera — exatamente o acoplamento que esta refatoração remove.

    dados é o conjunto já filtrado; dados_completos é o anterior aos
    filtros, para quando uma aba precisar comparar parte com total.
    """

    analise: "Analise"
    dados: pd.DataFrame
    dados_completos: pd.DataFrame
    data_corte: Optional[pd.Timestamp] = None
    nome_arquivo: str = ""


@dataclass(frozen=True)
class Aba:
    """Uma aba da análise: o rótulo e a função que a desenha."""

    rotulo: str
    renderizar: Callable[[ContextoAnalise], None]


@dataclass(frozen=True)
class Analise:
    """
    Uma análise oferecida pela aplicação.

    calcular_data_corte e preparo são declarados separadamente de
    propósito: antes, um único `preparar` calculava a data de corte por
    dentro e o app.py a calculava de novo para passar às abas. Separados,
    a data é obtida uma única vez, antes dos filtros — o que também
    garante que um filtro de período não mude a data de referência da
    análise.
    """

    nome: str
    abas: Tuple[Aba, ...]
    fontes: Tuple[Fonte, ...] = ()
    calcular_data_corte: Optional[Callable[[pd.DataFrame], pd.Timestamp]] = None

    # Recebe (dados, data_corte). A data vem None quando a análise não
    # declara calcular_data_corte.
    preparo: Optional[Callable[..., pd.DataFrame]] = None

    # Nome curto para o arquivo exportado. Vazio, é derivado da fonte
    # ou do nome da análise.
    identificador_arquivo: str = ""

    @property
    def usa_arquivo(self) -> bool:
        """Análises sem fonte não mostram upload nem filtros."""
        return bool(self.fontes)

    @property
    def fonte_unica(self) -> Fonte:
        """
        A única fonte da análise.

        Levanta erro em vez de devolver a primeira silenciosamente: uma
        análise de duas fontes que caísse aqui leria só metade dos dados.
        """
        if len(self.fontes) != 1:
            raise ValueError(
                f"Análise '{self.nome}' declara {len(self.fontes)} fonte(s); "
                "fonte_unica só vale para análises de um arquivo."
            )
        return self.fontes[0]

    @property
    def identificador(self) -> str:
        """Nome curto usado para nomear o arquivo exportado."""
        if self.identificador_arquivo:
            return self.identificador_arquivo
        if self.fontes:
            return self.fontes[0].layout.nome
        return self.nome.lower().replace(" ", "_")


# ---------------------------------------------------------------------
# Adaptadores das abas
#
# As funções de aba têm assinaturas próprias: algumas precisam da data de
# corte, outras não. Estes adaptadores dão a todas a mesma interface sem
# obrigar cada módulo de aba a conhecer o ContextoAnalise — e, mais
# importante, sem alterar nenhum arquivo de aba nesta refatoração.
# ---------------------------------------------------------------------
def _aba_cartoes(contexto: ContextoAnalise) -> None:
    renderizar_aba_cartoes(contexto.dados)


def _aba_metricas(contexto: ContextoAnalise) -> None:
    renderizar_aba_metricas(contexto.dados)


def _aba_resumo(contexto: ContextoAnalise) -> None:
    renderizar_aba_resumo(contexto.dados, contexto.data_corte)


def _aba_vencimentos(contexto: ContextoAnalise) -> None:
    renderizar_aba_vencimentos(contexto.dados, contexto.data_corte)


def _aba_dados(contexto: ContextoAnalise) -> None:
    renderizar_aba_dados(contexto)


def _aba_simulador(contexto: ContextoAnalise) -> None:
    renderizar_aba_simulador(contexto)


def _aba_historico(contexto: ContextoAnalise) -> None:
    renderizar_aba_historico(contexto)


def _aba_juros(contexto: ContextoAnalise) -> None:
    renderizar_aba_juros(contexto)


ABA_DADOS = Aba("🗂️ Dados", _aba_dados)


# ---------------------------------------------------------------------
# Análises
# ---------------------------------------------------------------------
ANALISES: Dict[str, Analise] = {
    QUITADOS: Analise(
        nome=QUITADOS,
        fontes=(
            Fonte(
                chave="titulos",
                rotulo="Relatório de títulos quitados",
                layout=LAYOUT_QUITADOS,
                assinatura=("Dt. Quitação", "Vlr Pago"),
            ),
        ),
        abas=(
            Aba("📊 Cartões", _aba_cartoes),
            Aba("📈 Métricas", _aba_metricas),
            ABA_DADOS,
        ),
    ),
    ABERTOS: Analise(
        nome=ABERTOS,
        fontes=(
            Fonte(
                chave="titulos",
                rotulo="Relatório de títulos em aberto",
                layout=LAYOUT_ABERTOS,
                assinatura=("Valor Aberto",),
            ),
        ),
        abas=(
            Aba("📋 Resumo", _aba_resumo),
            Aba("📅 Vencimentos", _aba_vencimentos),
            ABA_DADOS,
        ),
        calcular_data_corte=obter_data_corte,
        preparo=preparar_abertos,
    ),
    # Sem fonte declarada: o operador informa o faturamento e as
    # alíquotas na própria tela, e o app não pede upload nem filtros.
    # O identificador_arquivo existe para o nome do arquivo exportado
    # não sair com acento, como sairia do nome da análise.
    SIMULADOR: Analise(
        nome=SIMULADOR,
        abas=(
            Aba("🧮 Simulador", _aba_simulador),
            Aba("📈 Histórico", _aba_historico),
        ),
        identificador_arquivo="simulador_tributario",
    ),
    # Sem fonte e sem dado da empresa: só consulta APIs públicas. É a
    # primeira análise que abre sem nenhum arquivo importado.
    MERCADO: Analise(
        nome=MERCADO,
        abas=(Aba("💹 Juros", _aba_juros),),
        identificador_arquivo="mercado",
    ),
}


def sugerir_analise(df: pd.DataFrame) -> Optional[str]:
    """
    Identifica a qual análise o arquivo pertence pelas colunas presentes.

    Usado quando a validação falha, para trocar "coluna obrigatória
    ausente" por uma mensagem que diz qual análise o arquivo atende.
    """
    for nome, analise in ANALISES.items():
        for fonte in analise.fontes:
            if fonte.assinatura and all(
                coluna in df.columns for coluna in fonte.assinatura
            ):
                return nome
    return None