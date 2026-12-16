"""
Conexão com o banco local.

Este módulo não importa Streamlit: ele é núcleo e precisa rodar em teste
sem interface. Quem decide o que mostrar na tela é a aba.

Sobre check_same_thread: o Streamlit atende cada sessão em uma thread, e
o SQLite recusa, por padrão, uma conexão usada fora da thread que a
criou. Desligar essa checagem é necessário aqui e seguro porque o acesso
é serializado pelo pool do SQLAlchemy.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from src.core.persistencia.base import Base

# Pasta e arquivo padrão. A pasta está no .gitignore.
PASTA_PADRAO = Path("data")
ARQUIVO_PADRAO = "analises.db"

# Permite apontar para outro caminho (teste, outra máquina) sem mexer no
# código.
VARIAVEL_CAMINHO = "TITULOS_APP_BANCO"

# Escape para declarar que o disco é persistente mesmo onde a heurística
# abaixo diria o contrário.
VARIAVEL_PERSISTENTE = "TITULOS_APP_BANCO_PERSISTENTE"


def caminho_do_banco() -> Path:
    """
    Onde o arquivo do banco fica.

    Cria a pasta se não existir, para o app funcionar num clone novo —
    a pasta não vem do Git, justamente por guardar dado da empresa.
    """
    bruto = os.environ.get(VARIAVEL_CAMINHO)
    caminho = Path(bruto) if bruto else PASTA_PADRAO / ARQUIVO_PADRAO
    caminho.parent.mkdir(parents=True, exist_ok=True)
    return caminho


def armazenamento_persistente() -> bool:
    """
    Diz se o que for gravado sobrevive a um reinício.

    É uma heurística, e assumidamente conservadora: o Streamlit Cloud
    serve o código a partir de /mount/src e recria o container a cada
    deploy ou reboot, apagando o arquivo do banco sem avisar. Na dúvida,
    a resposta é "não", para a tela poder avisar o operador em vez de
    fingir que salvou.
    """
    if os.environ.get(VARIAVEL_PERSISTENTE) == "1":
        return True
    return not Path("/mount/src").exists()


@lru_cache(maxsize=None)
def obter_engine(url: str | None = None) -> Engine:
    """
    Engine única por URL.

    Em cache porque abrir engine a cada rerun do Streamlit criaria um
    pool novo a cada interação do operador.
    """
    if url is None:
        url = f"sqlite:///{caminho_do_banco()}"

    return create_engine(
        url,
        connect_args={"check_same_thread": False},
        future=True,
    )


def criar_tabelas(url: str | None = None) -> None:
    """
    Cria o que ainda não existe. Não altera tabela já criada.

    Atenção: só cria as tabelas cujo módulo já foi importado, porque é o
    import que as registra no Base.metadata. Quem chama é o app.py, que
    já conhece as análises — o núcleo não pode importá-las.

    Mudança de estrutura em tabela existente vai exigir migração; por
    isso o payload é versionado, para adiar esse momento.
    """
    Base.metadata.create_all(obter_engine(url))


@contextmanager
def sessao(url: str | None = None) -> Iterator[Session]:
    """
    Sessão com commit no sucesso e rollback no erro.

    O rollback evita deixar transação pela metade quando a tela levanta
    exceção no meio de um salvamento.
    """
    fabrica = sessionmaker(bind=obter_engine(url), expire_on_commit=False)
    with fabrica() as sessao_aberta:
        try:
            yield sessao_aberta
            sessao_aberta.commit()
        except Exception:
            sessao_aberta.rollback()
            raise