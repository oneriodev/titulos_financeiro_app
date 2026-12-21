"""
Testes do payload versão 2: bases do período e alíquotas dos encargos.

O que está em prova é a ida e a volta do JSON. O cálculo em si já tem
teste próprio; aqui importa que nada se perca na gravação e que um
cenário gravado na versão 1 continue abrindo.
"""

import json
from decimal import Decimal

import pytest

from src.analises.tributario.modelos import (
    BASE_FOLHA,
    BASE_RESULTADO,
    MODO_POR_DENTRO,
    BasesDoPeriodo,
    Opcoes,
    TributoSobreBase,
    regime_aliquota_unica,
)
from src.analises.tributario.motor.apuracao import apurar_de_preco_bruto
from src.analises.tributario.persistencia.repositorio import (
    carregar_cenario,
    listar_cenarios,
    montar_payload,
    salvar_cenario,
)
from src.analises.tributario.persistencia.tabelas import VERSAO_PAYLOAD_ATUAL
from src.core.persistencia.sessao import criar_tabelas

import src.analises.tributario.persistencia.tabelas  # noqa: F401


@pytest.fixture
def url_banco(tmp_path):
    url = f"sqlite:///{tmp_path / 'teste.db'}"
    criar_tabelas(url)
    return url


@pytest.fixture
def regime():
    return regime_aliquota_unica(Decimal("0.2625"), modo=MODO_POR_DENTRO)


@pytest.fixture
def resultado(regime):
    return apurar_de_preco_bruto(Decimal("100000"), regime, Opcoes())


@pytest.fixture
def periodo():
    return BasesDoPeriodo(
        compras_com_credito=Decimal("60000"),
        folha=Decimal("50000"),
        lucro_tributavel=Decimal("30000"),
    )


@pytest.fixture
def encargos():
    return (
        TributoSobreBase(
            codigo="inss",
            nome="INSS",
            base=BASE_FOLHA,
            aliquota=Decimal("0.20"),
        ),
        TributoSobreBase(
            codigo="irpj",
            nome="IRPJ",
            base=BASE_RESULTADO,
            aliquota=Decimal("0.15"),
            adicional_aliquota=Decimal("0.10"),
            adicional_limite=Decimal("20000"),
            ativo=False,
        ),
    )


def test_versao_do_payload_e_dois():
    assert VERSAO_PAYLOAD_ATUAL == 2


def test_payload_guarda_as_bases_do_periodo(
    regime, resultado, periodo
):
    payload = montar_payload(regime, resultado, Opcoes(), periodo)

    assert payload["periodo"]["compras_com_credito"] == "60000"
    assert payload["periodo"]["folha"] == "50000"
    assert payload["periodo"]["lucro_tributavel"] == "30000"


def test_sem_periodo_as_bases_ficam_zeradas(regime, resultado):
    payload = montar_payload(regime, resultado, Opcoes())

    assert Decimal(payload["periodo"]["folha"]) == Decimal("0")


def test_payload_guarda_as_aliquotas_dos_encargos(
    regime, resultado, periodo, encargos
):
    """
    As alíquotas vão junto para reabrir o cenário com o que valia na
    época, e não com o que está no YAML hoje.
    """
    payload = montar_payload(
        regime, resultado, Opcoes(), periodo, encargos
    )

    por_codigo = {e["codigo"]: e for e in payload["encargos"]}
    assert Decimal(por_codigo["inss"]["aliquota"]) == Decimal("0.20")
    assert Decimal(por_codigo["irpj"]["adicional_limite"]) == Decimal("20000")


def test_encargo_desligado_e_gravado_como_desligado(
    regime, resultado, periodo, encargos
):
    """
    Guardar também os desligados é o que permite repor a tela exatamente
    como estava.
    """
    payload = montar_payload(
        regime, resultado, Opcoes(), periodo, encargos
    )

    por_codigo = {e["codigo"]: e for e in payload["encargos"]}
    assert por_codigo["irpj"]["ativo"] is False
    assert por_codigo["inss"]["ativo"] is True


def test_payload_guarda_o_gera_credito_do_tributo(regime, resultado):
    payload = montar_payload(regime, resultado, Opcoes())
    assert "gera_credito" in payload["regime"]["tributos"][0]


def test_ida_e_volta_pelo_banco(
    url_banco, regime, resultado, periodo, encargos
):
    id_cenario = salvar_cenario(
        "Dezembro",
        "onerio",
        regime,
        resultado,
        Opcoes(),
        periodo=periodo,
        encargos=encargos,
        url=url_banco,
    )

    _, payload = carregar_cenario(id_cenario, url=url_banco)

    assert Decimal(payload["periodo"]["compras_com_credito"]) == Decimal(
        "60000"
    )
    assert len(payload["encargos"]) == 2


def test_salvar_sem_periodo_continua_funcionando(
    url_banco, regime, resultado
):
    """
    A chamada antiga, com cinco argumentos, não pode ter quebrado: os
    parâmetros novos entraram depois de url, com padrão.
    """
    id_cenario = salvar_cenario(
        "Só a venda", "onerio", regime, resultado, Opcoes(), url=url_banco
    )

    salvo, payload = carregar_cenario(id_cenario, url=url_banco)

    assert salvo.total_tributos == Decimal("26250")
    assert payload["encargos"] == []


def test_cenario_v1_continua_abrindo(url_banco, regime, resultado):
    """
    Simula um registro gravado antes da versão 2: sem as chaves
    'periodo' e 'encargos'. A leitura não pode estourar — o que falta é
    tratado como zero por quem consome.
    """
    import json as _json

    from src.analises.tributario.persistencia.tabelas import (
        CenarioTributario,
    )
    from src.core.persistencia.sessao import sessao

    payload_v1 = {
        "regime": {
            "codigo": regime.codigo,
            "nome": regime.nome,
            "tributos": [
                {
                    "codigo": t.codigo,
                    "nome": t.nome,
                    "aliquota": str(t.aliquota),
                    "modo": t.modo,
                    "ativo": t.ativo,
                    "compoe_icms": t.compoe_icms,
                    "base_pode_excluir_icms": t.base_pode_excluir_icms,
                }
                for t in regime.tributos
            ],
        },
        "opcoes": {"excluir_icms_da_base": False},
        "resultado": {
            "preco_bruto": "100000",
            "receita_liquida": "73750",
            "total_tributos": "26250",
            "carga_efetiva": "0.2625",
            "tributos": [],
        },
    }

    with sessao(url_banco) as aberta:
        registro = CenarioTributario(
            nome="Antigo",
            criado_por="onerio",
            regime=regime.codigo,
            faturamento_bruto=Decimal("100000"),
            total_tributos=Decimal("26250"),
            receita_liquida=Decimal("73750"),
            carga_efetiva=Decimal("0.2625"),
            versao_payload=1,
            payload=_json.dumps(payload_v1),
        )
        aberta.add(registro)
        aberta.flush()
        id_antigo = registro.id

    salvo, payload = carregar_cenario(id_antigo, url=url_banco)

    assert salvo.nome == "Antigo"
    assert "periodo" not in payload
    assert payload.get("encargos", []) == []


def test_payload_e_json_valido(regime, resultado, periodo, encargos):
    """Nenhum Decimal escapou para o JSON sem virar texto."""
    payload = montar_payload(
        regime, resultado, Opcoes(), periodo, encargos
    )
    assert json.loads(json.dumps(payload)) == payload


def test_listagem_nao_mudou(url_banco, regime, resultado, periodo):
    """
    O cabeçalho da tabela continua o mesmo: nada de coluna nova, nada de
    migração.
    """
    salvar_cenario(
        "Dezembro",
        "onerio",
        regime,
        resultado,
        Opcoes(),
        periodo=periodo,
        url=url_banco,
    )
    (salvo,) = listar_cenarios(url=url_banco)

    assert salvo.faturamento_bruto == Decimal("100000")
    assert salvo.carga_efetiva == Decimal("0.2625")