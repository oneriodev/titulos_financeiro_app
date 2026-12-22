"""
Cliente do SGS — Sistema Gerenciador de Séries Temporais do Banco Central.

Não faz cache: quem decide por quanto tempo guardar a resposta é a aba,
com st.cache_data. O núcleo não importa Streamlit, e é isso que permite
testar este módulo sem rede e sem interface.

Duas regras da API que o código precisa respeitar, válidas desde
26/03/2025 para séries diárias:

1. O filtro de datas virou obrigatório — sem ele a resposta vem
   truncada ou com erro.
2. O intervalo entre dataInicial e dataFinal é limitado a 10 anos.

Por isso buscar_serie exige as duas datas e recusa um intervalo maior
antes de chamar a API: melhor falhar aqui, com mensagem clara, do que
receber um erro genérico do servidor.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Tuple

import requests

from src.analises.mercado.series import (
    ErroDeFonte,
    PontoSerie,
    Serie,
    ordenar,
    para_decimal,
)

URL_BASE = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados"
FORMATO_DATA_API = "%d/%m/%Y"
LIMITE_DE_ANOS = 10
TEMPO_LIMITE_PADRAO = 10

FONTE = "Banco Central (SGS)"


def _validar_intervalo(inicio: date, fim: date, codigo_sgs: int) -> None:
    if inicio > fim:
        raise ValueError(
            f"Série SGS {codigo_sgs}: a data inicial é posterior à final."
        )

    # Aproximação de 10 anos em dias. Não precisa ser exata: serve para
    # recusar antes de a API recusar, com mensagem melhor.
    if (fim - inicio).days > LIMITE_DE_ANOS * 366:
        raise ValueError(
            f"Série SGS {codigo_sgs}: o intervalo passa de "
            f"{LIMITE_DE_ANOS} anos, que é o máximo aceito pela API."
        )


def _converter(dados, codigo_sgs: int) -> Tuple[PontoSerie, ...]:
    """
    Converte a lista do JSON em pontos.

    O SGS devolve [{"data": "dd/MM/aaaa", "valor": "15.00"}, ...].
    Qualquer coisa diferente disso é erro de fonte, não de programação:
    a API pode mudar, e o app precisa avisar em vez de quebrar.
    """
    if not isinstance(dados, list):
        raise ErroDeFonte(
            f"Série SGS {codigo_sgs}: a resposta não veio como lista."
        )

    pontos = []
    for item in dados:
        if not isinstance(item, dict) or "data" not in item or "valor" not in item:
            raise ErroDeFonte(
                f"Série SGS {codigo_sgs}: a resposta tem item fora do "
                "formato esperado."
            )

        try:
            quando = datetime.strptime(
                str(item["data"]), FORMATO_DATA_API
            ).date()
        except ValueError as erro:
            raise ErroDeFonte(
                f"Série SGS {codigo_sgs}: data em formato inesperado."
            ) from erro

        pontos.append(
            PontoSerie(
                data=quando,
                valor=para_decimal(
                    item["valor"], f"Série SGS {codigo_sgs}"
                ),
            )
        )

    return ordenar(tuple(pontos))


def buscar_serie(
    codigo_sgs: int,
    inicio: date,
    fim: date,
    codigo: str,
    nome: str,
    unidade: str,
    periodicidade: str,
    tempo_limite: int = TEMPO_LIMITE_PADRAO,
) -> Serie:
    """
    Busca uma série do SGS no intervalo informado.

    O tempo limite existe para a aba não ficar pendurada se o servidor
    do Banco Central estiver lento: melhor mostrar "não foi possível
    consultar" do que travar a tela.

    A mensagem de erro nomeia o código da série e o tipo de falha, nunca
    a URL completa: é a regra do projeto sobre erros que não expõem
    endereço nem conteúdo de terceiros.
    """
    _validar_intervalo(inicio, fim, codigo_sgs)

    parametros = {
        "formato": "json",
        "dataInicial": inicio.strftime(FORMATO_DATA_API),
        "dataFinal": fim.strftime(FORMATO_DATA_API),
    }

    try:
        resposta = requests.get(
            URL_BASE.format(codigo=codigo_sgs),
            params=parametros,
            timeout=tempo_limite,
        )
        resposta.raise_for_status()
        dados = resposta.json()
    except requests.Timeout as erro:
        raise ErroDeFonte(
            f"Série SGS {codigo_sgs}: o Banco Central não respondeu no "
            f"tempo limite de {tempo_limite}s."
        ) from erro
    except requests.RequestException as erro:
        raise ErroDeFonte(
            f"Série SGS {codigo_sgs}: falha ao consultar o Banco Central."
        ) from erro
    except ValueError as erro:
        # json() falhou: a API respondeu HTML de erro, por exemplo.
        raise ErroDeFonte(
            f"Série SGS {codigo_sgs}: a resposta não era JSON."
        ) from erro

    return Serie(
        codigo=codigo,
        nome=nome,
        unidade=unidade,
        fonte=FONTE,
        periodicidade=periodicidade,
        pontos=_converter(dados, codigo_sgs),
        consultada_em=datetime.now(timezone.utc),
    )