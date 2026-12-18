"""
Consolidação do impacto tributário: venda, crédito, folha e resultado.

Junta cálculos de natureza diferente — a apuração da venda (apuracao.py,
com por dentro/por fora e exclusão de base), o crédito das compras
(creditos.py) e os encargos (encargos.py) — num único retrato do que sai
do caixa.

Duas distinções que o código mantém separadas de propósito:

1. Débito não é desembolso. O que sai do caixa é o débito menos o
   crédito das compras. Por isso existem total_venda (o débito) e
   saldo_venda_a_recolher (o que efetivamente se paga).

2. Crédito maior que débito NÃO é dinheiro de volta: vira saldo credor,
   abatido no período seguinte. O saldo a recolher nunca fica negativo, e
   o excedente aparece em saldo_credor — senão alguém planejaria uma
   entrada de caixa que não existe.

ATENÇÃO ao indicador peso_sobre_faturamento: ele NÃO é uma alíquota.
Dividir INSS por faturamento mistura bases, porque a folha não incide
sobre a venda. É um indicador gerencial de quanto do que entrou foi
consumido por tributo, e não pode ser comparado com a alíquota de um
regime. A carga_efetiva da venda continua sendo o número comparável.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Dict, Tuple

from src.analises.tributario.modelos import (
    CreditoApurado,
    EncargoApurado,
    ResultadoVenda,
)

ZERO = Decimal("0")


@dataclass(frozen=True)
class ImpactoTributario:
    """
    O que a tributação consome, somando as famílias e abatendo créditos.

    Guarda o ResultadoVenda inteiro, e não só o total, para a tela poder
    mostrar a cascata da venda ao lado do consolidado sem recalcular.
    """

    venda: ResultadoVenda
    encargos: Tuple[EncargoApurado, ...] = ()
    creditos: Tuple[CreditoApurado, ...] = ()

    @property
    def total_venda(self) -> Decimal:
        """Débito: tributos incidentes sobre a venda, antes do crédito."""
        return self.venda.total_tributos

    @property
    def total_creditos(self) -> Decimal:
        """Crédito das compras do período."""
        return sum((c.valor for c in self.creditos), ZERO)

    @property
    def saldo_venda_a_recolher(self) -> Decimal:
        """
        Débito menos crédito, nunca abaixo de zero.

        Crédito que sobra não é restituído: vira saldo credor para o
        período seguinte (ver saldo_credor).
        """
        saldo = self.total_venda - self.total_creditos
        return saldo if saldo > ZERO else ZERO

    @property
    def saldo_credor(self) -> Decimal:
        """Crédito que sobrou e será abatido no período seguinte."""
        saldo = self.total_creditos - self.total_venda
        return saldo if saldo > ZERO else ZERO

    @property
    def total_encargos(self) -> Decimal:
        """Tributos sobre folha e sobre resultado."""
        return sum((e.valor for e in self.encargos), ZERO)

    @property
    def total_bruto(self) -> Decimal:
        """Débito mais encargos, antes de abater crédito."""
        return self.total_venda + self.total_encargos

    @property
    def total_geral(self) -> Decimal:
        """
        O que efetivamente sai do caixa no período.

        É o saldo a recolher da venda mais os encargos. Sem créditos
        informados, coincide com total_bruto.
        """
        return self.saldo_venda_a_recolher + self.total_encargos

    @property
    def peso_sobre_faturamento(self) -> Decimal:
        """
        Desembolso tributário ÷ faturamento bruto.

        NÃO é alíquota e não se compara com a de um regime: o numerador
        inclui tributos que não incidem sobre a venda e desconta crédito
        de compras. Serve para dimensionar o consumo de caixa.

        Faturamento zero devolve zero em vez de erro: simular só a folha,
        sem venda, é uso legítimo da tela.
        """
        if self.venda.preco_bruto == 0:
            return ZERO
        return self.total_geral / self.venda.preco_bruto

    @property
    def totais_por_base(self) -> Dict[str, Decimal]:
        """
        Total por família de base, para o gráfico de composição.

        A venda entra pelo saldo a recolher, não pelo débito: o gráfico
        mostra desembolso, e é o mesmo critério do total_geral.
        """
        totais: Dict[str, Decimal] = {"venda": self.saldo_venda_a_recolher}

        for encargo in self.encargos:
            totais[encargo.base] = totais.get(encargo.base, ZERO) + encargo.valor

        return totais


def consolidar(
    venda: ResultadoVenda,
    encargos: Tuple[EncargoApurado, ...] = (),
    creditos: Tuple[CreditoApurado, ...] = (),
) -> ImpactoTributario:
    """
    Junta a apuração da venda com os créditos e os encargos do período.

    Sem encargos nem créditos, devolve o retrato só da venda — e aí o
    peso_sobre_faturamento coincide com a carga_efetiva. É o estado em
    que a tela fica enquanto o operador não preenche nada.
    """
    return ImpactoTributario(
        venda=venda,
        encargos=tuple(encargos),
        creditos=tuple(creditos),
    )