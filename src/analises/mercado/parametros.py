"""
Leitura do config/mercado.yaml.

Separado das fontes de propósito: o cliente do SGS recebe código,
unidade e periodicidade prontos e não sabe de onde vieram. Isso deixa o
cliente testável sem arquivo em disco.

A validação aqui é mais dura do que parece necessário, e por um motivo
concreto: código de série errado traz dado errado com aparência de dado
certo. Uma série marcada como ativa sem código conferido é recusada na
leitura — a regra "confira antes de ativar" vira código, porque
comentário não impede ninguém.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import yaml

from src.analises.mercado.series import PERIODICIDADES

# .../src/analises/mercado/parametros.py
# parents: [0] mercado  [1] analises  [2] src  [3] raiz
CAMINHO_PADRAO = (
    Path(__file__).resolve().parents[3] / "config" / "mercado.yaml"
)


@dataclass(frozen=True)
class IndicadorConfig:
    """Um indicador declarado no YAML, já validado."""

    codigo: str
    nome: str
    fonte: str
    unidade: str
    periodicidade: str
    cache_horas: int
    ativa: bool
    codigo_sgs: Optional[int] = None
    conferida_em: str = ""
    observacao: str = ""

    def __post_init__(self) -> None:
        if self.periodicidade not in PERIODICIDADES:
            validas = ", ".join(PERIODICIDADES)
            raise ValueError(
                f"Indicador '{self.codigo}': periodicidade "
                f"'{self.periodicidade}' é inválida. Use: {validas}."
            )

        if self.cache_horas <= 0:
            raise ValueError(
                f"Indicador '{self.codigo}': cache_horas precisa ser "
                "maior que zero."
            )

        if not self.ativa:
            return

        # Daqui para baixo, só o que vale para série ativa.
        if self.codigo_sgs is None:
            raise ValueError(
                f"Indicador '{self.codigo}': está ativo mas não tem "
                "codigo_sgs. Rode scripts/conferir_serie_sgs.py antes "
                "de ativar."
            )

        if not self.conferida_em:
            raise ValueError(
                f"Indicador '{self.codigo}': está ativo mas não registra "
                "conferida_em. Confira o código contra a fonte e anote a "
                "data antes de ativar."
            )


@dataclass(frozen=True)
class ParametrosDeMercado:
    """Conteúdo do mercado.yaml já convertido e validado."""

    indicadores: Tuple[IndicadorConfig, ...]
    versao: int = 1
    atualizado_em: str = ""

    @property
    def ativos(self) -> Tuple[IndicadorConfig, ...]:
        """Só os indicadores ligados, que são os que a tela consulta."""
        return tuple(i for i in self.indicadores if i.ativa)

    def indicador(self, codigo: str) -> IndicadorConfig:
        for item in self.indicadores:
            if item.codigo == codigo:
                return item

        disponiveis = ", ".join(sorted(i.codigo for i in self.indicadores))
        raise KeyError(
            f"Indicador '{codigo}' não existe no mercado.yaml. "
            f"Disponíveis: {disponiveis}."
        )


def _montar_indicador(dados: Dict[str, Any]) -> IndicadorConfig:
    for campo in ("codigo", "nome", "fonte", "unidade", "periodicidade"):
        if campo not in dados:
            raise ValueError(
                f"Indicadores: um item está sem o campo obrigatório "
                f"'{campo}'."
            )

    bruto = dados.get("codigo_sgs")

    return IndicadorConfig(
        codigo=str(dados["codigo"]),
        nome=str(dados["nome"]),
        fonte=str(dados["fonte"]),
        unidade=str(dados["unidade"]),
        periodicidade=str(dados["periodicidade"]),
        cache_horas=int(dados.get("cache_horas", 6)),
        ativa=bool(dados.get("ativa", False)),
        codigo_sgs=int(bruto) if bruto is not None else None,
        conferida_em=str(dados.get("conferida_em") or ""),
        observacao=str(dados.get("observacao") or ""),
    )


def montar_parametros(dados: Dict[str, Any]) -> ParametrosDeMercado:
    """
    Converte o dicionário já lido do YAML em objetos validados.

    Fica separada de carregar_parametros para o teste poder montar
    parâmetros sem tocar em disco.
    """
    if not isinstance(dados, dict):
        raise ValueError("O arquivo de mercado não contém um mapeamento.")

    brutos = dados.get("indicadores")
    if not brutos:
        raise ValueError(
            "O arquivo de mercado não declara nenhum indicador em "
            "'indicadores'."
        )

    indicadores = tuple(_montar_indicador(item) for item in brutos)

    repetidos = {
        i.codigo for i in indicadores
        if sum(1 for j in indicadores if j.codigo == i.codigo) > 1
    }
    if repetidos:
        raise ValueError(
            "Códigos repetidos no mercado.yaml: "
            f"{', '.join(sorted(repetidos))}."
        )

    return ParametrosDeMercado(
        indicadores=indicadores,
        versao=int(dados.get("versao", 1)),
        atualizado_em=str(dados.get("atualizado_em", "")),
    )


def carregar_parametros(
    caminho: Optional[Path] = None,
) -> ParametrosDeMercado:
    """
    Lê e valida o arquivo de indicadores de mercado.

    Usa safe_load pelo mesmo motivo do tax_rates.yaml: load() comum
    permite instanciar objetos Python arbitrários, e não há razão para
    abrir essa porta num arquivo de configuração.
    """
    destino = Path(caminho) if caminho else CAMINHO_PADRAO

    if not destino.exists():
        raise FileNotFoundError(
            f"Arquivo de indicadores de mercado não encontrado: {destino}"
        )

    with destino.open("r", encoding="utf-8") as arquivo:
        dados = yaml.safe_load(arquivo)

    return montar_parametros(dados)