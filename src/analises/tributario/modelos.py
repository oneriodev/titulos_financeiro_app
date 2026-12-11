"""
Estruturas de dados do módulo tributário.

Python puro, sem Streamlit e sem pandas: estes objetos atravessam o
motor, o cálculo financeiro e as telas sem carregar nenhuma dependência
de interface. É o que permite o motor virar um serviço de back-end no
futuro sem reescrita.

Todos os valores monetários e todas as alíquotas são Decimal. O
arredondamento acontece só na apresentação (ver motor/arredondamento.py),
porque arredondar no meio do cálculo acumula erro de centavos quando o
resultado passa por várias etapas.
"""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Dict, Tuple

# ---------------------------------------------------------------------
# Modos de incidência
# ---------------------------------------------------------------------
MODO_POR_DENTRO = "dentro"
MODO_POR_FORA = "fora"
MODOS_VALIDOS = (MODO_POR_DENTRO, MODO_POR_FORA)

# Código e rótulo do tributo sintético usado no modo "alíquota única",
# em que o operador informa a carga total em vez de imposto por imposto.
CODIGO_CARGA_TOTAL = "carga_total"
NOME_CARGA_TOTAL = "Carga total"


@dataclass(frozen=True)
class Tributo:
    """
    Um tributo configurado, como vem do tax_rates.yaml.

    Os atributos compoe_icms e base_pode_excluir_icms existem para que a
    regra da exclusão do ICMS da base do PIS/COFINS fique declarada nos
    parâmetros, e não escrita no código procurando por nomes de tributo.
    """

    codigo: str
    nome: str
    aliquota: Decimal
    modo: str
    ativo: bool = True

    # O valor deste tributo é ICMS: é a parcela passível de exclusão.
    compoe_icms: bool = False

    # A base deste tributo desconta o ICMS quando a opção está ligada.
    base_pode_excluir_icms: bool = False

    def __post_init__(self) -> None:
        if self.modo not in MODOS_VALIDOS:
            raise ValueError(
                f"Tributo '{self.codigo}': modo '{self.modo}' é inválido. "
                f"Use {MODO_POR_DENTRO!r} ou {MODO_POR_FORA!r}."
            )

        if not isinstance(self.aliquota, Decimal):
            raise TypeError(
                f"Tributo '{self.codigo}': a alíquota precisa ser Decimal "
                "para não herdar o erro de arredondamento do float."
            )

        if self.aliquota < 0:
            raise ValueError(
                f"Tributo '{self.codigo}': alíquota negativa não faz sentido."
            )

        # Por dentro, uma alíquota de 100% consumiria todo o preço e a
        # receita líquida seria zero; acima disso, ficaria negativa.
        if self.modo == MODO_POR_DENTRO and self.aliquota >= Decimal("1"):
            raise ValueError(
                f"Tributo '{self.codigo}': alíquota por dentro de "
                f"{self.aliquota} não deixa receita líquida."
            )


@dataclass(frozen=True)
class Regime:
    """
    Um conjunto de tributos que incide sobre a mesma venda.

    O app compara dois regimes (atual e reforma), por isso o regime é um
    objeto próprio e não uma lista solta de tributos.
    """

    codigo: str
    nome: str
    tributos: Tuple[Tributo, ...]

    @property
    def ativos(self) -> Tuple[Tributo, ...]:
        """Só os tributos ligados, que são os que entram no cálculo."""
        return tuple(t for t in self.tributos if t.ativo)

    @property
    def modo(self) -> str:
        """
        Modo de incidência do regime.

        Um regime com tributos por dentro e por fora ao mesmo tempo
        exigiria resolver preço e imposto em conjunto, o que o motor
        ainda não faz. Em vez de devolver um número silenciosamente
        errado, recusa a configuração.
        """
        ativos = self.ativos

        if not ativos:
            raise ValueError(
                f"Regime '{self.codigo}' não tem nenhum tributo ativo."
            )

        modos = {t.modo for t in ativos}

        if len(modos) > 1:
            raise ValueError(
                f"Regime '{self.codigo}' mistura tributos por dentro e por "
                "fora. O motor ainda não trata essa combinação."
            )

        return modos.pop()

    @property
    def soma_aliquotas(self) -> Decimal:
        """Soma das alíquotas ativas, usada no cálculo por fora."""
        return sum((t.aliquota for t in self.ativos), Decimal("0"))


@dataclass(frozen=True)
class Opcoes:
    """Opções de cálculo que valem para o regime inteiro."""

    excluir_icms_da_base: bool = False


@dataclass(frozen=True)
class ParametrosTributarios:
    """
    Conteúdo do tax_rates.yaml já convertido e validado.

    Guarda os metadados do arquivo (versão, data e fonte) porque a tela
    precisa mostrar de quando são as alíquotas: um simulador que não diz
    a origem dos parâmetros convida o operador a confiar demais.
    """

    regimes: Dict[str, Regime]
    opcoes: Opcoes = field(default_factory=Opcoes)
    versao: int = 1
    atualizado_em: str = ""
    fonte: str = ""

    def regime(self, codigo: str) -> Regime:
        if codigo not in self.regimes:
            disponiveis = ", ".join(sorted(self.regimes))
            raise KeyError(
                f"Regime '{codigo}' não existe nos parâmetros. "
                f"Disponíveis: {disponiveis}."
            )
        return self.regimes[codigo]


@dataclass(frozen=True)
class TributoApurado:
    """Um tributo já calculado sobre uma venda concreta."""

    codigo: str
    nome: str
    aliquota: Decimal
    modo: str
    base: Decimal
    valor: Decimal


@dataclass(frozen=True)
class ResultadoVenda:
    """
    Resultado da apuração de uma venda em um regime.

    carga_efetiva é imposto ÷ preço bruto. Para um regime por fora, esse
    número é também a alíquota equivalente por dentro — é o que permite
    comparar IBS/CBS com ICMS e PIS/COFINS na mesma régua.
    """

    regime: str
    preco_bruto: Decimal
    receita_liquida: Decimal
    total_tributos: Decimal
    carga_efetiva: Decimal
    tributos: Tuple[TributoApurado, ...]

    @property
    def imposto_por_100(self) -> Decimal:
        """Quanto de imposto existe em cada R$ 100,00 vendidos."""
        return self.carga_efetiva * Decimal("100")


# ---------------------------------------------------------------------
# Construtor de conveniência
# ---------------------------------------------------------------------
def regime_aliquota_unica(
    aliquota: Decimal,
    modo: str = MODO_POR_DENTRO,
    codigo: str = "aliquota_unica",
    nome: str = "Alíquota única",
) -> Regime:
    """
    Monta um regime de um único tributo a partir da carga total.

    Atende o "modo alíquota única" da tela, em que o operador informa só
    a carga e quer ver o impacto, sem abrir imposto por imposto. Como é
    um Regime igual aos outros, segue pelo mesmo caminho de cálculo.
    """
    return Regime(
        codigo=codigo,
        nome=nome,
        tributos=(
            Tributo(
                codigo=CODIGO_CARGA_TOTAL,
                nome=NOME_CARGA_TOTAL,
                aliquota=aliquota,
                modo=modo,
            ),
        ),
    )