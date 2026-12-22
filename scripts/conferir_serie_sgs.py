"""
Confere um código de série do SGS contra a API do Banco Central.

Existe porque código de série não é auto-explicativo: pedir a 1178
achando que é CDI traz Selic, e o número aparece na tela com cara de
certo. Este script busca os últimos valores para você comparar com o
site do Banco Central antes de ativar a série no config/mercado.yaml.

Uso:
    python scripts/conferir_serie_sgs.py 1178
    python scripts/conferir_serie_sgs.py 4389 --dias 30

Não grava nada e não lê o YAML: é ferramenta de conferência, não parte
da aplicação.
"""

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

# Executado como "python scripts/conferir_serie_sgs.py", o Python põe a
# pasta scripts/ no caminho de import, e não a raiz do projeto — então
# "src" não seria encontrado. Acrescentar a raiz resolve sem exigir que
# o projeto seja instalado como pacote. Precisa vir antes dos imports de
# src, por isso não está junto dos outros lá em cima.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.analises.mercado.fontes.bcb_sgs import buscar_serie  # noqa: E402
from src.analises.mercado.series import ErroDeFonte  # noqa: E402


def main() -> None:
    analisador = argparse.ArgumentParser(description=__doc__)
    analisador.add_argument("codigo", type=int, help="Código SGS da série")
    analisador.add_argument(
        "--dias",
        type=int,
        default=15,
        help="Quantos dias para trás consultar (padrão: 15)",
    )
    argumentos = analisador.parse_args()

    fim = date.today()
    inicio = fim - timedelta(days=argumentos.dias)

    try:
        serie = buscar_serie(
            codigo_sgs=argumentos.codigo,
            inicio=inicio,
            fim=fim,
            codigo=f"sgs_{argumentos.codigo}",
            nome=f"Série SGS {argumentos.codigo}",
            unidade="(confira no site do Banco Central)",
            periodicidade="diaria",
        )
    except (ErroDeFonte, ValueError) as erro:
        print(f"Não foi possível consultar: {erro}")
        return

    if serie.vazia:
        print(
            f"A série {argumentos.codigo} não devolveu valores nos "
            f"últimos {argumentos.dias} dias. Pode ser série mensal ou "
            "trimestral: tente --dias 400."
        )
        return

    print(f"Série SGS {argumentos.codigo} — últimos valores:\n")
    for ponto in serie.pontos[-10:]:
        print(f"  {ponto.data:%d/%m/%Y}   {ponto.valor}")

    print(
        "\nCompare o nome, a unidade e estes valores com o catálogo em "
        "https://dadosabertos.bcb.gov.br antes de ativar a série no "
        "config/mercado.yaml."
    )


if __name__ == "__main__":
    main()