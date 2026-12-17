"""
Testes da persistência de cenários.

Cada teste tem o próprio arquivo de banco, criado em tmp_path pelo
pytest. Não uso sqlite em memória porque cada conexão abriria um banco
vazio diferente, e o teste passaria sem ter gravado nada. E não encosto
no data/analises.db de verdade: teste que escreve no banco da aplicação
é teste que um dia apaga dado do operador.
"""

from decimal import Decimal

import pytest

from src.analises.tributario.modelos import (
    MODO_POR_DENTRO,
    Opcoes,
    regime_aliquota_unica,
)
from src.analises.tributario.motor.apuracao import apurar_de_preco_bruto
from src.analises.tributario.persistencia.repositorio import (
    carregar_cenario,
    excluir_cenario,
    listar_cenarios,
    salvar_cenario,
)
from src.core.persistencia.sessao import criar_tabelas

# Import necessário para registrar a tabela no Base.metadata antes do
# create_all. Sem ele o banco nasce vazio.
import src.analises.tributario.persistencia.tabelas  # noqa: F401


@pytest.fixture
def url_banco(tmp_path):
    """Banco isolado, descartado junto com a pasta temporária do teste."""
    url = f"sqlite:///{tmp_path / 'teste.db'}"
    criar_tabelas(url)
    return url


@pytest.fixture
def regime():
    """Regime de alíquota única de 26,25% por dentro."""
    return regime_aliquota_unica(Decimal("0.2625"), modo=MODO_POR_DENTRO)


@pytest.fixture
def resultado(regime):
    """Cenário conhecido: 100.000 com carga de 26,25% por dentro."""
    return apurar_de_preco_bruto(Decimal("100000"), regime, Opcoes())


def test_salvar_devolve_id(url_banco, regime, resultado):
    id_cenario = salvar_cenario(
        "Base dezembro", "onerio", regime, resultado, Opcoes(), url=url_banco
    )
    assert isinstance(id_cenario, int)
    assert id_cenario > 0


def test_indicadores_voltam_como_decimal(url_banco, regime, resultado):
    """
    O ponto central da escolha de guardar como texto: o valor tem que
    voltar Decimal exato, não float aproximado.
    """
    salvar_cenario(
        "Base dezembro", "onerio", regime, resultado, Opcoes(), url=url_banco
    )
    (salvo,) = listar_cenarios(url=url_banco)

    assert isinstance(salvo.total_tributos, Decimal)
    assert salvo.total_tributos == Decimal("26250")
    assert salvo.receita_liquida == Decimal("73750")
    assert salvo.faturamento_bruto == Decimal("100000")


def test_regime_fica_gravado_pelo_codigo(url_banco, regime, resultado):
    salvar_cenario(
        "Base dezembro", "onerio", regime, resultado, Opcoes(), url=url_banco
    )
    (salvo,) = listar_cenarios(url=url_banco)
    assert salvo.regime == regime.codigo


def test_listagem_do_mais_recente_para_o_mais_antigo(
    url_banco, regime, resultado
):
    primeiro = salvar_cenario(
        "Primeiro", "onerio", regime, resultado, Opcoes(), url=url_banco
    )
    segundo = salvar_cenario(
        "Segundo", "onerio", regime, resultado, Opcoes(), url=url_banco
    )

    ids = [c.id for c in listar_cenarios(url=url_banco)]
    assert ids == [segundo, primeiro]


def test_payload_guarda_as_aliquotas_da_simulacao(
    url_banco, regime, resultado
):
    id_cenario = salvar_cenario(
        "Base dezembro", "onerio", regime, resultado, Opcoes(), url=url_banco
    )

    salvo, payload = carregar_cenario(id_cenario, url=url_banco)

    assert salvo.nome == "Base dezembro"
    assert payload["regime"]["codigo"] == regime.codigo
    assert Decimal(payload["regime"]["tributos"][0]["aliquota"]) == Decimal(
        "0.2625"
    )
    assert payload["opcoes"]["excluir_icms_da_base"] is False


def test_payload_guarda_valor_como_texto(url_banco, regime, resultado):
    """
    Garante a disciplina do Decimal na ida ao JSON: se algum dia alguém
    trocar por float, o tipo deixa de ser str e este teste acusa.
    """
    id_cenario = salvar_cenario(
        "Base dezembro", "onerio", regime, resultado, Opcoes(), url=url_banco
    )
    _, payload = carregar_cenario(id_cenario, url=url_banco)

    bruto = payload["resultado"]["total_tributos"]
    assert isinstance(bruto, str)
    assert Decimal(bruto) == Decimal("26250")


def test_payload_guarda_tributo_desligado(url_banco, regime, resultado):
    """
    O motivo de o Regime vir separado: o resultado só traz os tributos
    ativos, e reabrir o cenário precisa saber o que estava desligado.
    """
    id_cenario = salvar_cenario(
        "Base dezembro", "onerio", regime, resultado, Opcoes(), url=url_banco
    )
    _, payload = carregar_cenario(id_cenario, url=url_banco)

    salvos = payload["regime"]["tributos"]
    assert len(salvos) == len(regime.tributos)
    assert all("ativo" in t for t in salvos)


def test_carregar_id_inexistente_devolve_none(url_banco):
    assert carregar_cenario(999, url=url_banco) is None


def test_excluir_remove_o_registro(url_banco, regime, resultado):
    id_cenario = salvar_cenario(
        "Para apagar", "onerio", regime, resultado, Opcoes(), url=url_banco
    )

    assert excluir_cenario(id_cenario, url=url_banco) is True
    assert listar_cenarios(url=url_banco) == []


def test_excluir_id_inexistente_devolve_false(url_banco):
    assert excluir_cenario(999, url=url_banco) is False


def test_observacao_em_branco_vira_none(url_banco, regime, resultado):
    """Evita guardar string vazia, que na tela apareceria como campo sujo."""
    id_cenario = salvar_cenario(
        "Sem observacao",
        "onerio",
        regime,
        resultado,
        Opcoes(),
        observacao="   ",
        url=url_banco,
    )
    salvo, _ = carregar_cenario(id_cenario, url=url_banco)
    assert salvo.observacao is None


@pytest.mark.parametrize("nome", ["", "   "])
def test_nome_em_branco_e_recusado(url_banco, regime, resultado, nome):
    with pytest.raises(ValueError, match="nome do cenário"):
        salvar_cenario(
            nome, "onerio", regime, resultado, Opcoes(), url=url_banco
        )


def test_nome_longo_demais_e_recusado(url_banco, regime, resultado):
    """
    O SQLite aceitaria; um Postgres não. Validar em Python faz o
    comportamento ser o mesmo nos dois bancos.
    """
    with pytest.raises(ValueError, match="120 caracteres"):
        salvar_cenario(
            "x" * 121, "onerio", regime, resultado, Opcoes(), url=url_banco
        )


def test_usuario_em_branco_e_recusado(url_banco, regime, resultado):
    with pytest.raises(ValueError, match="usuário"):
        salvar_cenario(
            "Cenario", "", regime, resultado, Opcoes(), url=url_banco
        )