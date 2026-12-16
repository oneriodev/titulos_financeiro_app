"""
Tabela dos cenários tributários salvos.

Fica no módulo tributário, e não no núcleo, porque cenário é assunto
desta análise. Só a Base e o tipo de coluna vêm do núcleo.

Por que payload em JSON ao lado de colunas normais: as colunas servem
para comparar a série no tempo (a carga efetiva de março contra a de
dezembro) sem abrir cada registro; o payload guarda o cenário inteiro sem
amarrar o schema ao motor, que ainda vai ganhar novas famílias de base.
O campo versao_payload é o que permite ler um cenário salvo antes de uma
mudança no motor — sem ele, o primeiro ajuste quebraria o histórico.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from src.core.persistencia.base import Base, DecimalTexto

# Suba este número sempre que a estrutura do JSON mudar de forma que um
# cenário antigo não possa mais ser lido do mesmo jeito.
VERSAO_PAYLOAD_ATUAL = 1


class CenarioTributario(Base):
    """
    Um cenário de simulação salvo pelo operador.

    Guarda parâmetros e resultados agregados da empresa. Não guarda
    fornecedor, documento nem valor de título: isso é dado de terceiro e
    fica fora do banco enquanto o login não for endurecido.
    """

    __tablename__ = "cenario_tributario"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    nome: Mapped[str] = mapped_column(String(120), nullable=False)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    # Nome de login de quem salvou. Nunca a senha nem o hash.
    criado_por: Mapped[str] = mapped_column(String(60), nullable=False)

    regime: Mapped[str] = mapped_column(String(40), nullable=False)
    observacao: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Indicadores em coluna própria: é o que a comparação no tempo lê,
    # sem abrir o payload de todos os registros.
    faturamento_bruto: Mapped[Decimal] = mapped_column(
        DecimalTexto, nullable=False
    )
    total_tributos: Mapped[Decimal] = mapped_column(DecimalTexto, nullable=False)
    receita_liquida: Mapped[Decimal] = mapped_column(DecimalTexto, nullable=False)
    carga_efetiva: Mapped[Decimal] = mapped_column(DecimalTexto, nullable=False)

    versao_payload: Mapped[int] = mapped_column(
        Integer, nullable=False, default=VERSAO_PAYLOAD_ATUAL
    )
    payload: Mapped[str] = mapped_column(Text, nullable=False)

    def __repr__(self) -> str:
        return (
            f"<CenarioTributario id={self.id} nome={self.nome!r} "
            f"regime={self.regime!r}>"
        )


# A listagem da tela ordena por data decrescente; o índice evita varrer a
# tabela inteira quando o histórico crescer.
Index("ix_cenario_criado_em", CenarioTributario.criado_em.desc())