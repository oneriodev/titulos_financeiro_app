"""
Repositório dos cenários tributários.

Única porta entre a tela e o banco: a aba nunca fala com o SQLAlchemy
direto. É isso que permite trocar SQLite local por um banco gerenciado
mexendo só em src/core/persistencia/sessao.py.

Por que devolve dataclass e não objeto do ORM: o objeto do SQLAlchemy
fica preso à sessão que o criou, e o Streamlit refaz a tela a cada
clique. Guardar esse objeto no session_state daria DetachedInstanceError
na segunda interação do operador. Dataclass congelada é dado puro.

Por que os valores viajam como texto no JSON: json.dumps não serializa
Decimal, e converter para float aqui reintroduziria o erro binário que o
motor evita desde o começo.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from functools import lru_cache

from sqlalchemy import select

from src.analises.tributario.modelos import (
    BasesDoPeriodo,
    Opcoes,
    Regime,
    ResultadoVenda,
    TributoSobreBase,
)
from src.analises.tributario.persistencia.tabelas import (
    VERSAO_PAYLOAD_ATUAL,
    CenarioTributario,
)
from src.core.persistencia.sessao import criar_tabelas, sessao

# O SQLite ignora o limite do String(120); um Postgres não ignoraria.
# Validar em Python é o que faz o comportamento ser igual nos dois.
TAMANHO_MAXIMO_NOME = 120
TAMANHO_MAXIMO_USUARIO = 60


@lru_cache(maxsize=None)
def garantir_banco(url: str | None = None) -> None:
    """
    Cria a tabela na primeira chamada do processo.

    Em cache porque o Streamlit refaz a tela a cada clique, e rodar
    create_all a cada interação seria ida ao disco à toa.

    Fica aqui, e não no app.py, porque é este módulo que conhece a
    tabela — o import dela no topo do arquivo é o que a registra no
    Base.metadata. Se um dia houver tabela de outra análise, aí sim vale
    centralizar a criação no ponto de entrada.
    """
    criar_tabelas(url)


@dataclass(frozen=True)
class ResumoCenario:
    """
    O cabeçalho de um cenário salvo, sem o payload.

    É o que a listagem e os gráficos de comparação no tempo consomem:
    tudo o que precisam já está aqui, sem abrir o JSON de cada registro.
    """

    id: int
    nome: str
    criado_em: datetime
    criado_por: str
    regime: str
    observacao: str | None
    faturamento_bruto: Decimal
    total_tributos: Decimal
    receita_liquida: Decimal
    carga_efetiva: Decimal


def _para_resumo(registro: CenarioTributario) -> ResumoCenario:
    """Converte a linha do banco no dado puro que a tela recebe."""
    return ResumoCenario(
        id=registro.id,
        nome=registro.nome,
        criado_em=registro.criado_em,
        criado_por=registro.criado_por,
        regime=registro.regime,
        observacao=registro.observacao,
        faturamento_bruto=registro.faturamento_bruto,
        total_tributos=registro.total_tributos,
        receita_liquida=registro.receita_liquida,
        carga_efetiva=registro.carga_efetiva,
    )


def montar_payload(
    regime: Regime,
    resultado: ResultadoVenda,
    opcoes: Opcoes,
    periodo: BasesDoPeriodo | None = None,
    encargos: tuple[TributoSobreBase, ...] = (),
) -> dict:
    """
    Serializa o cenário inteiro para o campo JSON.

    Recebe o Regime separado porque ResultadoVenda.regime guarda só o
    código dele, como texto, e a lista resultado.tributos traz apenas os
    tributos que estavam ativos — sem as flags ativo, compoe_icms,
    base_pode_excluir_icms e gera_credito. Sem o Regime, reabrir o
    cenário não conseguiria repor os tributos que o operador tinha
    desligado.

    Guarda as ENTRADAS do período e as ALÍQUOTAS dos encargos, nunca os
    valores calculados: estes saem daquelas, e guardar resultado
    derivado é convite a ficar inconsistente. As alíquotas vão junto
    pelo mesmo motivo do regime — se o YAML mudar o INSS de 20% para
    21%, reabrir um cenário de dezembro tem que mostrar os 20% que
    valiam, não os 21% de hoje.
    """
    periodo = periodo or BasesDoPeriodo()

    return {
        "regime": {
            "codigo": regime.codigo,
            "nome": regime.nome,
            "tributos": [
                {
                    "codigo": tributo.codigo,
                    "nome": tributo.nome,
                    "aliquota": str(tributo.aliquota),
                    "modo": tributo.modo,
                    "ativo": tributo.ativo,
                    "compoe_icms": tributo.compoe_icms,
                    "base_pode_excluir_icms": tributo.base_pode_excluir_icms,
                    "gera_credito": tributo.gera_credito,
                }
                for tributo in regime.tributos
            ],
        },
        "opcoes": {
            "excluir_icms_da_base": opcoes.excluir_icms_da_base,
        },
        "periodo": {
            "compras_com_credito": str(periodo.compras_com_credito),
            "folha": str(periodo.folha),
            "lucro_tributavel": str(periodo.lucro_tributavel),
        },
        "encargos": [
            {
                "codigo": encargo.codigo,
                "nome": encargo.nome,
                "base": encargo.base,
                "aliquota": str(encargo.aliquota),
                "ativo": encargo.ativo,
                "adicional_aliquota": str(encargo.adicional_aliquota),
                "adicional_limite": str(encargo.adicional_limite),
                "observacao": encargo.observacao,
            }
            for encargo in encargos
        ],
        "resultado": {
            "preco_bruto": str(resultado.preco_bruto),
            "receita_liquida": str(resultado.receita_liquida),
            "total_tributos": str(resultado.total_tributos),
            "carga_efetiva": str(resultado.carga_efetiva),
            "tributos": [
                {
                    "codigo": tributo.codigo,
                    "nome": tributo.nome,
                    "aliquota": str(tributo.aliquota),
                    "modo": tributo.modo,
                    "base": str(tributo.base),
                    "valor": str(tributo.valor),
                }
                for tributo in resultado.tributos
            ],
        },
    }


def _validar_texto(valor: str, rotulo: str, tamanho: int) -> str:
    """Recusa vazio e texto longo demais, com mensagem sem dado dentro."""
    limpo = (valor or "").strip()
    if not limpo:
        raise ValueError(f"{rotulo} não pode ficar em branco.")
    if len(limpo) > tamanho:
        raise ValueError(f"{rotulo} passa de {tamanho} caracteres.")
    return limpo


def salvar_cenario(
    nome: str,
    criado_por: str,
    regime: Regime,
    resultado: ResultadoVenda,
    opcoes: Opcoes,
    observacao: str | None = None,
    url: str | None = None,
    periodo: BasesDoPeriodo | None = None,
    encargos: tuple[TributoSobreBase, ...] = (),
) -> int:
    """
    Grava um cenário e devolve o id.

    Dois detalhes de vocabulário que não são óbvios:

    - resultado.preco_bruto vira faturamento_bruto. O motor chama de
      preço bruto (é o preço da venda) o que a tela chama de faturamento
      bruto (vocabulário gerencial). A tradução acontece aqui, num ponto
      só.
    - resultado.regime já é o código do regime em texto, não o objeto.
      Por isso o Regime vem como parâmetro separado, para o payload.

    Os parâmetros periodo e encargos vêm depois de url de propósito:
    assim as chamadas que já existiam continuam válidas sem mudança.
    """
    nome_limpo = _validar_texto(nome, "O nome do cenário", TAMANHO_MAXIMO_NOME)
    usuario_limpo = _validar_texto(
        criado_por, "O usuário", TAMANHO_MAXIMO_USUARIO
    )

    registro = CenarioTributario(
        nome=nome_limpo,
        criado_por=usuario_limpo,
        regime=resultado.regime,
        observacao=(observacao or "").strip() or None,
        faturamento_bruto=resultado.preco_bruto,
        total_tributos=resultado.total_tributos,
        receita_liquida=resultado.receita_liquida,
        carga_efetiva=resultado.carga_efetiva,
        versao_payload=VERSAO_PAYLOAD_ATUAL,
        payload=json.dumps(
            montar_payload(regime, resultado, opcoes, periodo, encargos),
            ensure_ascii=False,
        ),
    )

    with sessao(url) as aberta:
        aberta.add(registro)
        aberta.flush()  # força o INSERT para o id existir antes do commit
        return registro.id


def listar_cenarios(
    limite: int = 100, url: str | None = None
) -> list[ResumoCenario]:
    """
    Cenários salvos, do mais recente para o mais antigo.

    O id entra como critério de desempate porque dois cenários salvos no
    mesmo segundo teriam o mesmo criado_em, e a ordem ficaria instável
    entre uma consulta e outra.
    """
    consulta = (
        select(CenarioTributario)
        .order_by(
            CenarioTributario.criado_em.desc(),
            CenarioTributario.id.desc(),
        )
        .limit(limite)
    )

    with sessao(url) as aberta:
        return [_para_resumo(r) for r in aberta.scalars(consulta)]


def carregar_cenario(
    id_cenario: int, url: str | None = None
) -> tuple[ResumoCenario, dict] | None:
    """
    Devolve o resumo e o payload já decodificado, ou None se não existir.

    A tela precisa dos dois: o resumo para o cabeçalho, o payload para
    repor as alíquotas nos campos.

    Não normaliza o payload por versão: quem consome usa .get com padrão
    zero. Um cenário gravado na versão 1 simplesmente não tem as chaves
    'periodo' e 'encargos'.
    """
    with sessao(url) as aberta:
        registro = aberta.get(CenarioTributario, id_cenario)
        if registro is None:
            return None
        return _para_resumo(registro), json.loads(registro.payload)


def excluir_cenario(id_cenario: int, url: str | None = None) -> bool:
    """
    Apaga um cenário. Devolve False se o id não existia.

    Não devolve erro para id inexistente porque dois operadores podem
    excluir o mesmo registro quase ao mesmo tempo, e o segundo não fez
    nada de errado.
    """
    with sessao(url) as aberta:
        registro = aberta.get(CenarioTributario, id_cenario)
        if registro is None:
            return False
        aberta.delete(registro)
        return True