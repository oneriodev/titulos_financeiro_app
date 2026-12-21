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

# ---------------------------------------------------------------------
# Famílias de base de cálculo
# ---------------------------------------------------------------------
# Sobre o que o tributo incide. A família da venda é tratada pelo motor
# de apuração (modelos Tributo e Regime, abaixo); as demais seguem por um
# caminho próprio, porque não são lineares no preço: a folha não cresce
# com a venda do dia, e o lucro tributável não é fração do faturamento.
BASE_VENDA = "venda"
BASE_FOLHA = "folha"
BASE_RESULTADO = "resultado"

BASES_FORA_DA_VENDA = (BASE_FOLHA, BASE_RESULTADO)

ROTULOS_DE_BASE = {
    BASE_VENDA: "Faturamento",
    BASE_FOLHA: "Folha de pagamento",
    BASE_RESULTADO: "Lucro tributável",
}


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

    # A compra deste tributo gera crédito a abater do débito da venda.
    # Declarado aqui, e não deduzido do nome: ICMS-ST não gera, porque o
    # imposto já foi recolhido antes na cadeia.
    gera_credito: bool = False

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


# ---------------------------------------------------------------------
# Tributos fora da base da venda
# ---------------------------------------------------------------------
@dataclass(frozen=True)
class TributoSobreBase:
    """
    Tributo que incide sobre folha ou sobre resultado.

    É um modelo separado de Tributo, e não um campo a mais nele, porque
    as regras não se misturam: aqui não existe por dentro/por fora nem
    exclusão de ICMS da base, e lá não existe adicional por faixa.
    Juntar os dois encheria as duas classes de atributo que a outra
    ignora.

    O adicional existe por causa do IRPJ: além da alíquota normal, há
    uma alíquota extra sobre o que excede um limite no período. Fica
    declarado aqui, nos parâmetros, e não escrito no código procurando
    pelo nome do tributo.
    """

    codigo: str
    nome: str
    base: str
    aliquota: Decimal
    ativo: bool = True

    # Alíquota adicional sobre a parcela da base que excede o limite.
    adicional_aliquota: Decimal = Decimal("0")
    adicional_limite: Decimal = Decimal("0")

    # Observação exibida na tela. Serve para dizer, por exemplo, que o
    # FGTS não é tributo e sim depósito do trabalhador, mas sai do caixa
    # na mesma guia.
    observacao: str = ""

    def __post_init__(self) -> None:
        if self.base not in BASES_FORA_DA_VENDA:
            validas = ", ".join(BASES_FORA_DA_VENDA)
            raise ValueError(
                f"Tributo '{self.codigo}': base '{self.base}' é inválida "
                f"para esta família. Use uma de: {validas}."
            )

        for rotulo, valor in (
            ("alíquota", self.aliquota),
            ("alíquota adicional", self.adicional_aliquota),
            ("limite do adicional", self.adicional_limite),
        ):
            if not isinstance(valor, Decimal):
                raise TypeError(
                    f"Tributo '{self.codigo}': a {rotulo} precisa ser "
                    "Decimal para não herdar o erro do float."
                )
            if valor < 0:
                raise ValueError(
                    f"Tributo '{self.codigo}': {rotulo} negativa não faz "
                    "sentido."
                )

        # Alíquota de 100% ou mais significaria tributo maior que a
        # própria base.
        for rotulo, valor in (
            ("alíquota", self.aliquota),
            ("alíquota adicional", self.adicional_aliquota),
        ):
            if valor >= Decimal("1"):
                raise ValueError(
                    f"Tributo '{self.codigo}': {rotulo} de {valor} "
                    "ultrapassaria a própria base."
                )


@dataclass(frozen=True)
class EncargoApurado:
    """
    Um tributo fora da base da venda, já calculado.

    Guarda o adicional em campo próprio para a tela poder mostrar a
    composição: um IRPJ que soma alíquota normal e adicional exibido
    como número único esconde de onde veio.
    """

    codigo: str
    nome: str
    base: str
    base_valor: Decimal
    aliquota: Decimal
    valor_normal: Decimal
    valor_adicional: Decimal
    observacao: str = ""

    @property
    def valor(self) -> Decimal:
        """Tributo devido no período."""
        return self.valor_normal + self.valor_adicional

    @property
    def aliquota_efetiva(self) -> Decimal:
        """
        Tributo ÷ base. Com adicional, fica acima da alíquota nominal.

        Devolve zero quando a base é zero, em vez de dividir por zero:
        base zerada é situação normal (mês sem lucro tributável), não
        erro de configuração.
        """
        if self.base_valor == 0:
            return Decimal("0")
        return self.valor / self.base_valor

@dataclass(frozen=True)
class CreditoApurado:
    """
    Crédito de um tributo sobre as compras do período.

    A alíquota aqui é a do próprio regime, o que é uma aproximação: o
    crédito real é o destacado na nota do fornecedor, que varia pelo
    estado de origem e pelo produto. Serve para dimensionar o caixa, não
    para apurar.
    """

    codigo: str
    nome: str
    base_valor: Decimal
    aliquota: Decimal
    valor: Decimal

@dataclass(frozen=True)
class BasesDoPeriodo:
    """
    O que o operador informa além do faturamento.

    Existe para não espalhar três parâmetros soltos pelas assinaturas do
    repositório e da tela. Todos com padrão zero: simular só a venda é o
    uso mais comum.
    """

    compras_com_credito: Decimal = Decimal("0")
    folha: Decimal = Decimal("0")
    lucro_tributavel: Decimal = Decimal("0")

    @property
    def vazio(self) -> bool:
        """Nada informado: a tela não tem o que consolidar."""
        return (
            self.compras_com_credito == 0
            and self.folha == 0
            and self.lucro_tributavel == 0
        )

# ---------------------------------------------------------------------
# Parâmetros do arquivo
# ---------------------------------------------------------------------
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

    # Tributos fora da base da venda. Ficam no nível do arquivo, e não
    # dentro de cada regime, porque a Reforma não os altera: são os
    # mesmos no cenário atual e no da Reforma.
    encargos: Tuple[TributoSobreBase, ...] = ()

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

    @property
    def encargos_ativos(self) -> Tuple[TributoSobreBase, ...]:
        """Só os encargos ligados, que são os que entram no cálculo."""
        return tuple(e for e in self.encargos if e.ativo)


# ---------------------------------------------------------------------
# Resultado da apuração da venda
# ---------------------------------------------------------------------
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