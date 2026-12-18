"""
Leitura do config/tax_rates.yaml.

Separado do cálculo de propósito: a apuração recebe objetos Regime
prontos e não sabe de onde vieram. Isso deixa o motor testável sem
arquivo em disco e permite que a tela entregue alíquotas editadas pelo
operador sem gravar nada.

As alíquotas do YAML chegam como float e são convertidas via str() antes
de virar Decimal. Decimal(0.17) carrega o erro binário do float
(0.17000000000000001...); Decimal(str(0.17)) é exatamente 0.17.
"""

from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Dict, Optional

import yaml

from src.analises.tributario.modelos import (
    Opcoes,
    ParametrosTributarios,
    Regime,
    Tributo,
    TributoSobreBase,
)

# .../src/analises/tributario/motor/parametros.py
# parents: [0] motor  [1] tributario  [2] analises  [3] src  [4] raiz
CAMINHO_PADRAO = (
    Path(__file__).resolve().parents[4] / "config" / "tax_rates.yaml"
)


def para_decimal(valor: Any, contexto: str) -> Decimal:
    """
    Converte um valor do YAML em Decimal sem herdar o erro do float.

    Aceita int, float e str; qualquer outro tipo é erro de configuração.
    """
    if isinstance(valor, Decimal):
        return valor

    if isinstance(valor, bool) or not isinstance(valor, (int, float, str)):
        raise TypeError(
            f"{contexto}: '{valor}' não é um número utilizável como alíquota."
        )

    try:
        return Decimal(str(valor))
    except InvalidOperation as erro:
        raise ValueError(
            f"{contexto}: '{valor}' não é um número válido."
        ) from erro


def _montar_tributo(dados: Dict[str, Any], regime: str) -> Tributo:
    """Monta um Tributo da venda a partir de um item da lista do YAML."""
    for campo in ("codigo", "nome", "aliquota", "modo"):
        if campo not in dados:
            raise ValueError(
                f"Regime '{regime}': um tributo está sem o campo "
                f"obrigatório '{campo}'."
            )

    codigo = str(dados["codigo"])

    return Tributo(
        codigo=codigo,
        nome=str(dados["nome"]),
        aliquota=para_decimal(
            dados["aliquota"], f"Regime '{regime}', tributo '{codigo}'"
        ),
        modo=str(dados["modo"]),
        ativo=bool(dados.get("ativo", True)),
        compoe_icms=bool(dados.get("compoe_icms", False)),
        base_pode_excluir_icms=bool(
            dados.get("base_pode_excluir_icms", False)
        ),
        gera_credito=bool(dados.get("gera_credito", False)),
    )


def _montar_encargo(dados: Dict[str, Any]) -> TributoSobreBase:
    """
    Monta um tributo fora da base da venda, a partir do YAML.

    Os campos do adicional são opcionais: a maioria dos encargos não tem
    faixa. Ausentes, viram zero, e aí o adicional não produz valor
    nenhum — não é preciso condicional no cálculo.
    """
    for campo in ("codigo", "nome", "base", "aliquota"):
        if campo not in dados:
            raise ValueError(
                f"Encargos: um tributo está sem o campo obrigatório "
                f"'{campo}'."
            )

    codigo = str(dados["codigo"])
    contexto = f"Encargo '{codigo}'"

    return TributoSobreBase(
        codigo=codigo,
        nome=str(dados["nome"]),
        base=str(dados["base"]),
        aliquota=para_decimal(dados["aliquota"], contexto),
        ativo=bool(dados.get("ativo", True)),
        adicional_aliquota=para_decimal(
            dados.get("adicional_aliquota", 0), f"{contexto} (adicional)"
        ),
        adicional_limite=para_decimal(
            dados.get("adicional_limite", 0), f"{contexto} (limite)"
        ),
        observacao=str(dados.get("observacao", "")),
    )


def montar_parametros(dados: Dict[str, Any]) -> ParametrosTributarios:
    """
    Converte o dicionário já lido do YAML em objetos validados.

    Fica separada de carregar_parametros para que o teste possa montar
    parâmetros a partir de um dicionário, sem tocar em disco.
    """
    if not isinstance(dados, dict):
        raise ValueError("O arquivo de parâmetros não contém um mapeamento.")

    regimes_brutos = dados.get("regimes")
    if not regimes_brutos:
        raise ValueError(
            "O arquivo de parâmetros não declara nenhum regime em 'regimes'."
        )

    regimes: Dict[str, Regime] = {}
    for codigo, conteudo in regimes_brutos.items():
        lista = (conteudo or {}).get("tributos") or []
        if not lista:
            raise ValueError(
                f"Regime '{codigo}' não declara nenhum tributo."
            )

        regimes[codigo] = Regime(
            codigo=str(codigo),
            nome=str((conteudo or {}).get("nome", codigo)),
            tributos=tuple(
                _montar_tributo(item, str(codigo)) for item in lista
            ),
        )

    opcoes_brutas = dados.get("opcoes") or {}

    # Seção opcional: um arquivo sem encargos continua válido, e é o
    # caso de quem só quer simular a tributação da venda.
    encargos_brutos = dados.get("encargos") or []
    encargos = tuple(_montar_encargo(item) for item in encargos_brutos)

    return ParametrosTributarios(
        regimes=regimes,
        opcoes=Opcoes(
            excluir_icms_da_base=bool(
                opcoes_brutas.get("excluir_icms_da_base", False)
            )
        ),
        encargos=encargos,
        versao=int(dados.get("versao", 1)),
        atualizado_em=str(dados.get("atualizado_em", "")),
        fonte=str(dados.get("fonte", "")),
    )


def carregar_parametros(
    caminho: Optional[Path] = None,
) -> ParametrosTributarios:
    """
    Lê e valida o arquivo de parâmetros tributários.

    Usa safe_load: o YAML é um arquivo de configuração do projeto, mas
    load() comum permite instanciar objetos Python arbitrários e não há
    motivo para abrir essa porta.
    """
    destino = Path(caminho) if caminho else CAMINHO_PADRAO

    if not destino.exists():
        raise FileNotFoundError(
            f"Arquivo de parâmetros tributários não encontrado: {destino}"
        )

    with destino.open("r", encoding="utf-8") as arquivo:
        dados = yaml.safe_load(arquivo)

    return montar_parametros(dados)