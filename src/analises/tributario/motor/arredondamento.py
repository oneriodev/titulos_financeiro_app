"""
Arredondamento para apresentação.

O motor calcula com a precisão cheia do Decimal e arredonda só aqui, na
borda da exibição. Arredondar no meio da conta acumula diferença de
centavos quando o valor passa por várias etapas — e numa cascata com
imposto, desconto, CMV e margem são muitas etapas.

ROUND_HALF_UP é o arredondamento que o usuário brasileiro espera
(R$ 0,125 -> R$ 0,13). O padrão do Python é ROUND_HALF_EVEN, que levaria
R$ 0,125 para R$ 0,12 e pareceria erro na tela.
"""

from decimal import ROUND_HALF_UP, Decimal

CENTAVOS = Decimal("0.01")
QUATRO_CASAS = Decimal("0.0001")
DUAS_CASAS_PERCENTUAL = Decimal("0.01")


def arredondar_moeda(valor: Decimal) -> Decimal:
    """Arredonda para centavos: 2 casas, meio para cima."""
    return Decimal(valor).quantize(CENTAVOS, rounding=ROUND_HALF_UP)


def arredondar_taxa(valor: Decimal) -> Decimal:
    """
    Arredonda uma alíquota em fração para 4 casas.

    Quatro casas na fração equivalem a duas casas no percentual
    (0.2095 -> 20,95%), que é a precisão que o operador lê na tela.
    """
    return Decimal(valor).quantize(QUATRO_CASAS, rounding=ROUND_HALF_UP)


def para_percentual(fracao: Decimal, casas: int = 2) -> Decimal:
    """
    Converte uma fração em percentual já arredondado.

    0.209486 -> 20.95 com casas=2. A conversão fica aqui para que
    nenhuma tela multiplique por 100 por conta própria e acabe exibindo
    precisão que o cálculo não garante.
    """
    quantizador = Decimal("1").scaleb(-casas)
    return (Decimal(fracao) * Decimal("100")).quantize(
        quantizador, rounding=ROUND_HALF_UP
    )


def formatar_moeda(valor: Decimal) -> str:
    """
    Formata no padrão brasileiro: R$ 1.234.567,89.

    Mesma lógica do núcleo compartilhado (core/ui/components.py), mas
    recebendo Decimal: a troca passa por um marcador temporário porque
    ponto e vírgula se invertem entre os dois padrões.
    """
    texto = f"{arredondar_moeda(valor):,.2f}"
    texto = texto.replace(",", "#").replace(".", ",").replace("#", ".")
    return f"R$ {texto}"


def formatar_percentual(fracao: Decimal, casas: int = 2) -> str:
    """Formata uma fração como percentual brasileiro: 20,95%."""
    texto = f"{para_percentual(fracao, casas):.{casas}f}"
    return f"{texto.replace('.', ',')}%"