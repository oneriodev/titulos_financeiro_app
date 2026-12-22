"""
Testes da Análise de Mercado — leitura, validação e indicadores.

Nenhum teste toca a rede: a resposta da API é simulada com JSON escrito
no próprio teste, via monkeypatch no requests.get. É o que permite
rodar o pytest sem internet e sem depender de o Banco Central estar no
ar.
"""

from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
import requests

from src.analises.mercado import indicadores
from src.analises.mercado.fontes import bcb_sgs
from src.analises.mercado.series import (
    ErroDeFonte,
    PontoSerie,
    Serie,
    para_decimal,
)


class RespostaFalsa:
    """Imita o objeto que requests.get devolve."""

    def __init__(self, dados=None, erro_http=None, nao_e_json=False):
        self._dados = dados
        self._erro_http = erro_http
        self._nao_e_json = nao_e_json

    def raise_for_status(self):
        if self._erro_http:
            raise self._erro_http

    def json(self):
        if self._nao_e_json:
            raise ValueError("resposta não era JSON")
        return self._dados


def responder(monkeypatch, resposta):
    monkeypatch.setattr(
        requests, "get", lambda *args, **kwargs: resposta
    )


def buscar(**extras):
    """Chamada padrão, para os testes não repetirem sete argumentos."""
    padrao = dict(
        codigo_sgs=1178,
        inicio=date(2026, 12, 1),
        fim=date(2026, 12, 20),
        codigo="selic",
        nome="Selic anualizada",
        unidade="% ao ano",
        periodicidade="diaria",
    )
    padrao.update(extras)
    return bcb_sgs.buscar_serie(**padrao)


# ------------------------------------------------------------------
# Leitura da fonte
# ------------------------------------------------------------------
def test_le_a_resposta_do_sgs(monkeypatch):
    responder(
        monkeypatch,
        RespostaFalsa(
            [
                {"data": "01/12/2026", "valor": "15.00"},
                {"data": "02/12/2026", "valor": "15.25"},
            ]
        ),
    )

    serie = buscar()

    assert len(serie.pontos) == 2
    assert serie.pontos[0].data == date(2026, 12, 1)
    assert serie.pontos[0].valor == Decimal("15.00")
    assert serie.fonte == "Banco Central (SGS)"


def test_ordena_do_mais_antigo_para_o_mais_novo(monkeypatch):
    responder(
        monkeypatch,
        RespostaFalsa(
            [
                {"data": "05/12/2026", "valor": "15.50"},
                {"data": "01/12/2026", "valor": "15.00"},
            ]
        ),
    )

    serie = buscar()

    assert [p.data.day for p in serie.pontos] == [1, 5]
    assert serie.ultimo.valor == Decimal("15.50")


def test_serie_vazia_nao_e_erro(monkeypatch):
    """
    Resposta vazia é legítima — feriado, mês ainda não divulgado. A tela
    precisa distinguir isso de falha.
    """
    responder(monkeypatch, RespostaFalsa([]))

    serie = buscar()

    assert serie.vazia
    assert serie.ultimo is None


def test_resposta_fora_do_formato_vira_erro_de_fonte(monkeypatch):
    responder(monkeypatch, RespostaFalsa({"mensagem": "erro"}))

    with pytest.raises(ErroDeFonte, match="não veio como lista"):
        buscar()


def test_item_sem_as_chaves_esperadas_vira_erro_de_fonte(monkeypatch):
    responder(monkeypatch, RespostaFalsa([{"dia": "01/12/2026"}]))

    with pytest.raises(ErroDeFonte, match="fora do formato"):
        buscar()


def test_data_em_formato_inesperado_vira_erro_de_fonte(monkeypatch):
    responder(
        monkeypatch,
        RespostaFalsa([{"data": "2026-12-01", "valor": "15.00"}]),
    )

    with pytest.raises(ErroDeFonte, match="formato inesperado"):
        buscar()


def test_valor_nao_numerico_vira_erro_de_fonte(monkeypatch):
    responder(
        monkeypatch,
        RespostaFalsa([{"data": "01/12/2026", "valor": "indisponível"}]),
    )

    with pytest.raises(ErroDeFonte, match="não numérico"):
        buscar()


def test_tempo_limite_vira_erro_de_fonte(monkeypatch):
    def estourar(*args, **kwargs):
        raise requests.Timeout()

    monkeypatch.setattr(requests, "get", estourar)

    with pytest.raises(ErroDeFonte, match="tempo limite"):
        buscar()


def test_resposta_que_nao_e_json_vira_erro_de_fonte(monkeypatch):
    responder(monkeypatch, RespostaFalsa(nao_e_json=True))

    with pytest.raises(ErroDeFonte, match="não era JSON"):
        buscar()


def test_mensagem_de_erro_nao_expoe_a_url(monkeypatch):
    """
    Regra do projeto: erro na tela não mostra endereço de terceiro.
    """
    def estourar(*args, **kwargs):
        raise requests.ConnectionError()

    monkeypatch.setattr(requests, "get", estourar)

    with pytest.raises(ErroDeFonte) as capturado:
        buscar()

    assert "api.bcb.gov.br" not in str(capturado.value)


# ------------------------------------------------------------------
# Limites da API
# ------------------------------------------------------------------
def test_intervalo_maior_que_dez_anos_e_recusado():
    """
    A API limita a 10 anos desde 26/03/2025. Recusar aqui dá uma
    mensagem melhor que o erro genérico do servidor.
    """
    with pytest.raises(ValueError, match="10 anos"):
        buscar(inicio=date(2010, 1, 1), fim=date(2026, 12, 20))


def test_data_inicial_depois_da_final_e_recusada():
    with pytest.raises(ValueError, match="posterior"):
        buscar(inicio=date(2026, 12, 20), fim=date(2026, 12, 1))


# ------------------------------------------------------------------
# Modelo
# ------------------------------------------------------------------
def test_periodicidade_invalida_e_recusada():
    with pytest.raises(ValueError, match="periodicidade"):
        Serie(
            codigo="x",
            nome="X",
            unidade="%",
            fonte="Teste",
            periodicidade="semanal",
            pontos=(),
            consultada_em=datetime.now(timezone.utc),
        )


def test_para_decimal_aceita_texto_da_api():
    assert para_decimal("15.25", "teste") == Decimal("15.25")


def test_para_decimal_recusa_nulo():
    with pytest.raises(ErroDeFonte, match="ausente"):
        para_decimal(None, "teste")


# ------------------------------------------------------------------
# Indicadores
# ------------------------------------------------------------------
def serie_mensal(valores):
    """Série mensal sintética terminando em dezembro de 2026."""
    pontos = tuple(
        PontoSerie(
            data=date(2026, mes, 1),
            valor=Decimal(str(valor)),
        )
        for mes, valor in enumerate(valores, start=1)
    )
    return Serie(
        codigo="teste",
        nome="Teste",
        unidade="% ao ano",
        fonte="Teste",
        periodicidade="mensal",
        pontos=pontos,
        consultada_em=datetime.now(timezone.utc),
    )


def test_resumo_traz_o_valor_mais_recente():
    serie = serie_mensal([10] * 11 + [12])
    resumo = indicadores.resumir(serie)

    assert resumo.atual == Decimal("12")
    assert resumo.referencia == date(2026, 12, 1)


def test_media_da_janela_de_doze_meses():
    """Onze meses a 10 e um a 12: média 10,1666..."""
    serie = serie_mensal([10] * 11 + [12])
    resumo = indicadores.resumir(serie)

    assert resumo.quantidade_de_pontos == 12
    assert resumo.media_do_periodo == Decimal("122") / Decimal("12")


def test_diferenca_sai_em_pontos_e_nao_em_porcentagem():
    """
    De uma média de 10 para um atual de 12 são 2 pontos. Dizer "subiu
    20%" seria outra informação.
    """
    serie = serie_mensal([10] * 12)
    serie = Serie(
        codigo=serie.codigo,
        nome=serie.nome,
        unidade=serie.unidade,
        fonte=serie.fonte,
        periodicidade=serie.periodicidade,
        pontos=serie.pontos[:-1]
        + (PontoSerie(date(2026, 12, 1), Decimal("12")),),
        consultada_em=serie.consultada_em,
    )

    resumo = indicadores.resumir(serie)
    media = resumo.media_do_periodo

    assert resumo.diferenca_em_pontos == Decimal("12") - media


def test_serie_vazia_nao_tem_resumo():
    serie = Serie(
        codigo="x",
        nome="X",
        unidade="%",
        fonte="Teste",
        periodicidade="mensal",
        pontos=(),
        consultada_em=datetime.now(timezone.utc),
    )

    assert indicadores.resumir(serie) is None


def test_janela_ignora_pontos_fora_dos_doze_meses():
    """
    Um ponto de 2024 não pode entrar na média dos últimos 12 meses de
    uma série que termina em dezembro de 2026.
    """
    serie = serie_mensal([10] * 12)
    com_antigo = Serie(
        codigo=serie.codigo,
        nome=serie.nome,
        unidade=serie.unidade,
        fonte=serie.fonte,
        periodicidade=serie.periodicidade,
        pontos=(PontoSerie(date(2024, 1, 1), Decimal("50")),)
        + serie.pontos,
        consultada_em=serie.consultada_em,
    )

    resumo = indicadores.resumir(com_antigo)

    assert resumo.quantidade_de_pontos == 12
    assert resumo.media_do_periodo == Decimal("10")