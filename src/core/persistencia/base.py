"""
Base declarativa e tipos de coluna compartilhados.

Este módulo é núcleo: ele não conhece nenhuma análise. Cada módulo de
análise declara as próprias tabelas importando a Base daqui, e todas
acabam no mesmo Base.metadata — é o que permite criar tudo de uma vez.

Por que texto e não float para dinheiro: o motor tributário trabalha em
Decimal para não acumular erro binário. O SQLite não tem tipo decimal
nativo, e gravar em REAL devolveria 26249.999999999996 — jogando fora a
disciplina do motor justamente na fronteira com o banco.
"""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.types import Text, TypeDecorator


class Base(DeclarativeBase):
    """Base declarativa de todas as tabelas do app."""


class DecimalTexto(TypeDecorator):
    """
    Guarda Decimal como TEXT e devolve Decimal.

    Passa por str() na ida para aceitar também int e float sem herdar o
    erro binário do float: Decimal(str(26250.0)) é exato,
    Decimal(26250.0) não é garantido.
    """

    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        """Python -> banco."""
        if value is None:
            return None
        return str(Decimal(str(value)))

    def process_result_value(self, value, dialect):
        """Banco -> Python."""
        if value is None:
            return None
        return Decimal(value)