"""
Consolidação do impacto tributário: venda + folha + resultado.

Junta o que vem de dois cálculos de natureza diferente — a apuração da
venda (apuracao.py, com por dentro/por fora e exclusão de base) e os
encargos (encargos.py, base × alíquota) — num único retrato do que sai
do caixa.

ATENÇÃO ao indicador peso_sobre_faturamento: ele NÃO é uma alíquota.
Dividir INSS por faturamento mistura bases, porque a folha não incide
sobre a venda. É um indicador gerencial de quanto do que entrou foi
consumido por tributo, e não pode ser comparado com a alíquota de um
regime. A carga_efetiva da venda continua sendo o número comparável.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Dict, Tuple

from src.analises.tributario.modelos import EncargoApurado, ResultadoVenda

ZERO = Decimal("0")


@dataclass(frozen=True)
class ImpactoTributario:
    """
    O que a tributação consome, somando as três famílias.

    Guarda o ResultadoVenda inteiro, e não só o total, para a tela poder
    mostrar a cascata da venda ao lado do consolidado sem recalcular.
    """

    venda: ResultadoVenda
    encargos: Tuple[EncargoApurado, ...]

    @property
    def total_venda(self) -> Decimal:
        """Tributos incidentes sobre a venda."""
        return self.venda.total_tributos

    @property
    def total_encargos(self) -> Decimal:
        """Tributos sobre folha e sobre resultado."""
        return sum((e.valor for e in self.encargos), ZERO)

    @property
    def total_geral(self) -> Decimal:
        """Tudo o que sai do caixa por conta de tributo no período."""
        return self.total_venda + self.total_encargos

    @property
    def peso_sobre_faturamento(self) -> Decimal:
        """
        Total de tributos ÷ faturamento bruto.

        NÃO é alíquota e não se compara com a de um regime: o numerador
        inclui tributos que não incidem sobre a venda. Serve para
        dimensionar o consumo de caixa, nada além disso.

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

        A venda entra com a chave 'venda' para o retrato ficar completo
        num dicionário só.
        """
        totais: Dict[str, Decimal] = {"venda": self.total_venda}

        for encargo in self.encargos:
            totais[encargo.base] = totais.get(encargo.base, ZERO) + encargo.valor

        return totais


def consolidar(
    venda: ResultadoVenda,
    encargos: Tuple[EncargoApurado, ...] = (),
) -> ImpactoTributario:
    """
    Junta a apuração da venda com os encargos do período.

    Sem encargos informados, devolve o retrato só da venda — e aí o
    peso_sobre_faturamento coincide com a carga_efetiva. É o estado em
    que a tela fica enquanto o operador não preenche folha nem lucro.
    """
    return ImpactoTributario(venda=venda, encargos=tuple(encargos))