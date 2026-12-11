"""
Testes da apuração de tributos sobre uma venda.

Cobrem os casos de teste mínimos registrados no documento de contexto e
as guardas que impedem o motor de devolver um número errado em silêncio.

Todos os valores são comparados depois de arredondar para centavos: o
motor calcula com a precisão cheia do Decimal de propósito, então
126,5000000000000000000000000 é o resultado certo de uma divisão por
dízima, e não um defeito. O arredondamento mora na apresentação.
"""

from decimal import Decimal

import pytest

from src.analises.tributario.modelos import (
    MODO_POR_DENTRO,
    MODO_POR_FORA,
    Opcoes,
    Regime,
    Tributo,
    regime_aliquota_unica,
)
from src.analises.tributario.motor.apuracao import (
    apurar_de_preco_bruto,
    apurar_de_receita_liquida,
    carga_efetiva,
)
from src.analises.tributario.motor.arredondamento import (
    arredondar_moeda,
    arredondar_taxa,
)

SEM_EXCLUSAO = Opcoes(excluir_icms_da_base=False)
COM_EXCLUSAO = Opcoes(excluir_icms_da_base=True)


def _regime_atual() -> Regime:
    """
    Regime atual montado no próprio teste, não lido do YAML.

    O teste da matemática não pode depender de um arquivo de parâmetros
    que o analista vai editar: se amanhã o ICMS do YAML virar 18%, este
    teste continua válido.
    """
    return Regime(
        codigo="atual",
        nome="Regime atual",
        tributos=(
            Tributo(
                codigo="icms",
                nome="ICMS",
                aliquota=Decimal("0.17"),
                modo=MODO_POR_DENTRO,
                compoe_icms=True,
            ),
            Tributo(
                codigo="pis",
                nome="PIS",
                aliquota=Decimal("0.0165"),
                modo=MODO_POR_DENTRO,
                base_pode_excluir_icms=True,
            ),
            Tributo(
                codigo="cofins",
                nome="COFINS",
                aliquota=Decimal("0.076"),
                modo=MODO_POR_DENTRO,
                base_pode_excluir_icms=True,
            ),
        ),
    )


# ---------------------------------------------------------------------
# Casos de teste mínimos do documento de contexto
# ---------------------------------------------------------------------
def test_venda_de_100_com_aliquota_unica_de_20_por_dentro():
    """Imposto R$ 20,00 e receita líquida R$ 80,00."""
    resultado = apurar_de_preco_bruto(
        Decimal("100"), regime_aliquota_unica(Decimal("0.20"))
    )

    assert arredondar_moeda(resultado.total_tributos) == Decimal("20.00")
    assert arredondar_moeda(resultado.receita_liquida) == Decimal("80.00")


def test_liquido_de_100_com_iva_de_26_5_por_fora():
    """
    Imposto R$ 26,50, preço final R$ 126,50 e equivalente por dentro de
    20,95%. É o sentido natural do IBS/CBS: o imposto se soma ao líquido.
    """
    iva = regime_aliquota_unica(Decimal("0.265"), modo=MODO_POR_FORA)
    resultado = apurar_de_receita_liquida(Decimal("100"), iva)

    assert arredondar_moeda(resultado.total_tributos) == Decimal("26.50")
    assert arredondar_moeda(resultado.preco_bruto) == Decimal("126.50")
    assert arredondar_taxa(resultado.carga_efetiva) == Decimal("0.2095")


def test_icms_mais_pis_cofins_sobre_100_sem_exclusao():
    """Impostos R$ 26,25 e receita líquida R$ 73,75."""
    resultado = apurar_de_preco_bruto(
        Decimal("100"), _regime_atual(), SEM_EXCLUSAO
    )

    assert arredondar_moeda(resultado.total_tributos) == Decimal("26.25")
    assert arredondar_moeda(resultado.receita_liquida) == Decimal("73.75")


def test_exclusao_do_icms_reduz_a_base_do_pis_cofins():
    """
    Com a opção ligada, PIS e COFINS passam a incidir sobre R$ 83,00
    (100 − 17 de ICMS), e não sobre os R$ 100,00 cheios.

    Total: 17,00 + 1,3695 + 6,308 = 24,6775.
    """
    resultado = apurar_de_preco_bruto(
        Decimal("100"), _regime_atual(), COM_EXCLUSAO
    )

    por_codigo = {t.codigo: t for t in resultado.tributos}

    assert arredondar_moeda(por_codigo["icms"].base) == Decimal("100.00")
    assert arredondar_moeda(por_codigo["pis"].base) == Decimal("83.00")
    assert arredondar_moeda(por_codigo["cofins"].base) == Decimal("83.00")

    assert arredondar_moeda(resultado.total_tributos) == Decimal("24.68")
    assert arredondar_moeda(resultado.receita_liquida) == Decimal("75.32")


def test_exclusao_do_icms_sempre_reduz_a_carga():
    """
    Comparação entre as duas opções, sem depender dos números exatos.

    Protege contra uma inversão de sinal que fizesse a exclusão
    aumentar o imposto em vez de reduzir.
    """
    regime = _regime_atual()

    sem = apurar_de_preco_bruto(Decimal("100"), regime, SEM_EXCLUSAO)
    com = apurar_de_preco_bruto(Decimal("100"), regime, COM_EXCLUSAO)

    assert com.total_tributos < sem.total_tributos
    assert com.receita_liquida > sem.receita_liquida


# ---------------------------------------------------------------------
# Propriedades do motor
# ---------------------------------------------------------------------
def test_apurar_dos_dois_sentidos_fecha_no_mesmo_ponto():
    """
    Partir do líquido e voltar partindo do bruto tem de reproduzir o
    líquido original, em qualquer regime.

    É o teste que garante que as duas funções públicas não divergiram:
    elas compartilham a carga efetiva justamente para isso.
    """
    regimes = (
        regime_aliquota_unica(Decimal("0.265"), modo=MODO_POR_FORA),
        regime_aliquota_unica(Decimal("0.20")),
        _regime_atual(),
    )

    for regime in regimes:
        ida = apurar_de_receita_liquida(Decimal("1000"), regime)
        volta = apurar_de_preco_bruto(ida.preco_bruto, regime)

        assert arredondar_moeda(volta.receita_liquida) == Decimal("1000.00")


def test_imposto_e_proporcional_ao_preco():
    """
    Dobrar o preço dobra o imposto: as bases são lineares no preço, o que
    é o que autoriza o motor a calcular a carga uma vez sobre R$ 1,00 e
    só escalar depois.
    """
    regime = _regime_atual()

    cem = apurar_de_preco_bruto(Decimal("100"), regime)
    duzentos = apurar_de_preco_bruto(Decimal("200"), regime)

    assert arredondar_moeda(duzentos.total_tributos) == arredondar_moeda(
        cem.total_tributos * 2
    )


def test_carga_efetiva_nao_depende_do_valor_da_venda():
    """A carga é uma fração do preço; o valor da venda não a altera."""
    regime = _regime_atual()

    assert carga_efetiva(regime) == apurar_de_preco_bruto(
        Decimal("37.90"), regime
    ).carga_efetiva


def test_imposto_por_100_acompanha_a_carga_efetiva():
    """
    O KPI "imposto em cada R$ 100 vendidos" é a carga em pontos
    percentuais — conferido aqui para a tela não refazer a conta.
    """
    resultado = apurar_de_preco_bruto(
        Decimal("100"), regime_aliquota_unica(Decimal("0.2625"))
    )

    assert arredondar_moeda(resultado.imposto_por_100) == Decimal("26.25")


def test_venda_zero_nao_quebra_e_nao_inventa_carga():
    """
    Venda zerada é dado possível (categoria sem movimento no período).
    Deve devolver zero, e a carga efetiva não pode dividir por zero.
    """
    resultado = apurar_de_preco_bruto(
        Decimal("0"), regime_aliquota_unica(Decimal("0.20"))
    )

    assert resultado.total_tributos == Decimal("0")
    assert resultado.receita_liquida == Decimal("0")


def test_tributo_desligado_nao_entra_na_conta():
    """
    Cada tributo é ligável na tela. Um tributo inativo não pode aparecer
    no resultado nem somar valor.
    """
    regime = Regime(
        codigo="teste",
        nome="Teste",
        tributos=(
            Tributo(
                codigo="icms",
                nome="ICMS",
                aliquota=Decimal("0.17"),
                modo=MODO_POR_DENTRO,
            ),
            Tributo(
                codigo="icms_st",
                nome="ICMS-ST",
                aliquota=Decimal("0.12"),
                modo=MODO_POR_DENTRO,
                ativo=False,
            ),
        ),
    )

    resultado = apurar_de_preco_bruto(Decimal("100"), regime)

    assert [t.codigo for t in resultado.tributos] == ["icms"]
    assert arredondar_moeda(resultado.total_tributos) == Decimal("17.00")


# ---------------------------------------------------------------------
# Guardas: o motor recusa em vez de devolver número errado
# ---------------------------------------------------------------------
def test_regime_que_mistura_por_dentro_e_por_fora_e_recusado():
    """
    Resolver preço e imposto em conjunto com os dois modos no mesmo
    regime é conta que o motor ainda não faz. Recusar é melhor que
    devolver um valor plausível e errado.
    """
    regime = Regime(
        codigo="misto",
        nome="Misto",
        tributos=(
            Tributo("icms", "ICMS", Decimal("0.17"), MODO_POR_DENTRO),
            Tributo("cbs", "CBS", Decimal("0.0865"), MODO_POR_FORA),
        ),
    )

    with pytest.raises(ValueError, match="mistura"):
        apurar_de_preco_bruto(Decimal("100"), regime)


def test_regime_sem_tributo_ativo_e_recusado():
    """
    Todos os tributos desligados provavelmente é engano na tela. Zero de
    imposto por configuração vazia é diferente de alíquota zero legítima.
    """
    regime = Regime(
        codigo="vazio",
        nome="Vazio",
        tributos=(
            Tributo(
                "icms", "ICMS", Decimal("0.17"), MODO_POR_DENTRO, ativo=False
            ),
        ),
    )

    with pytest.raises(ValueError, match="nenhum tributo ativo"):
        apurar_de_preco_bruto(Decimal("100"), regime)


def test_soma_por_dentro_de_100_por_cento_e_recusada():
    """Sem receita líquida, o resultado não representa venda nenhuma."""
    regime = Regime(
        codigo="impossivel",
        nome="Impossível",
        tributos=(
            Tributo("a", "A", Decimal("0.60"), MODO_POR_DENTRO),
            Tributo("b", "B", Decimal("0.40"), MODO_POR_DENTRO),
        ),
    )

    with pytest.raises(ValueError, match="não deixa receita líquida"):
        apurar_de_preco_bruto(Decimal("100"), regime)


def test_aliquota_por_dentro_acima_de_100_e_recusada_na_criacao():
    """A validação está no próprio Tributo, antes de chegar ao cálculo."""
    with pytest.raises(ValueError, match="não deixa receita líquida"):
        Tributo("x", "X", Decimal("1.5"), MODO_POR_DENTRO)


def test_modo_invalido_e_recusado_na_criacao():
    with pytest.raises(ValueError, match="inválido"):
        Tributo("x", "X", Decimal("0.17"), "por_dentro")


def test_preco_negativo_e_recusado():
    """
    Devolução não é venda com preço negativo: entra como devolução na
    cascata gerencial, não aqui.
    """
    with pytest.raises(ValueError, match="não pode ser negativo"):
        apurar_de_preco_bruto(
            Decimal("-10"), regime_aliquota_unica(Decimal("0.20"))
        )


def test_preco_em_float_e_recusado():
    """
    Float no preço traria o erro binário para dentro do motor. A
    mensagem precisa dizer como converter, porque é o erro mais provável
    de quem chama o motor pela primeira vez.
    """
    with pytest.raises(TypeError, match="Decimal"):
        apurar_de_preco_bruto(100.0, regime_aliquota_unica(Decimal("0.20")))


def test_aliquota_em_float_e_recusada():
    with pytest.raises(TypeError, match="Decimal"):
        Tributo("x", "X", 0.17, MODO_POR_DENTRO)