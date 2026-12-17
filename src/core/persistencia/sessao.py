"""
Conexão com o banco.

Este módulo não importa Streamlit: ele é núcleo e precisa rodar em teste
sem interface. Quem lê os secrets e aponta a URL é o app.py, chamando
configurar_banco uma vez na inicialização.

Sem URL configurada, cai no SQLite local. É isso que mantém o teste na
máquina do desenvolvedor separado do histórico de produção: só o
ambiente que tem a seção [banco] nos secrets vai para o Postgres.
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

# Pasta e arquivo padrão do SQLite. A pasta está no .gitignore.
PASTA_PADRAO = Path("data")
ARQUIVO_PADRAO = "analises.db"

# Permitem apontar o banco sem mexer no código (teste, CI, outra
# máquina). A variável de URL vence o caminho de arquivo.
VARIAVEL_URL = "TITULOS_APP_BANCO_URL"
VARIAVEL_CAMINHO = "TITULOS_APP_BANCO"

# Escape para declarar disco persistente onde a heurística diria o
# contrário.
VARIAVEL_PERSISTENTE = "TITULOS_APP_BANCO_PERSISTENTE"

# URL definida pela aplicação em tempo de execução.
_url_configurada: str | None = None


def configurar_banco(url: str | None) -> None:
    """
    Define a URL usada quando nenhuma for passada explicitamente.

    Chamada uma vez pelo app.py, a partir de st.secrets. Receber None ou
    texto vazio é o caso normal do ambiente local: significa "use o
    SQLite".
    """
    global _url_configurada
    _url_configurada = (url or "").strip() or None


def caminho_do_banco() -> Path:
    """
    Onde o arquivo do SQLite fica.

    Cria a pasta se não existir, para o app funcionar num clone novo — a
    pasta não vem do Git, justamente por guardar dado da empresa.
    """
    bruto = os.environ.get(VARIAVEL_CAMINHO)
    caminho = Path(bruto) if bruto else PASTA_PADRAO / ARQUIVO_PADRAO
    caminho.parent.mkdir(parents=True, exist_ok=True)
    return caminho


def url_do_banco() -> str:
    """
    A URL em vigor, na ordem: configurada > variável de ambiente > SQLite.
    """
    if _url_configurada:
        return _url_configurada

    bruto = os.environ.get(VARIAVEL_URL)
    if bruto:
        return bruto

    return f"sqlite:///{caminho_do_banco()}"


def _e_sqlite(url: str) -> bool:
    return url.startswith("sqlite")


def _opcoes_de_conexao(url: str) -> dict:
    """
    Opções do engine conforme o banco.

    O check_same_thread é exclusivo do SQLite: o Streamlit atende cada
    sessão numa thread, e o SQLite recusa conexão usada fora da thread
    que a criou. Passar esse argumento ao psycopg impediria a conexão de
    abrir.

    No Postgres gerenciado, o pre_ping existe porque o Neon suspende o
    compute quando fica ocioso: a primeira consulta depois disso pegaria
    uma conexão morta no pool. O pre_ping testa antes de usar e reabre
    sozinho. O recycle descarta conexão velha antes que o servidor a
    derrube por tempo.
    """
    if _e_sqlite(url):
        return {"connect_args": {"check_same_thread": False}}

    return {"pool_pre_ping": True, "pool_recycle": 300}


def armazenamento_persistente(url: str | None = None) -> bool:
    """
    Diz se o que for gravado sobrevive a um reinício.

    Com banco externo a resposta é sim, porque o dado não mora no disco
    do container. Com SQLite é uma heurística, e assumidamente
    conservadora: o Streamlit Cloud serve o código a partir de
    /mount/src e recria o container a cada deploy, apagando o arquivo
    sem avisar. Na dúvida, a resposta é "não", para a tela poder avisar
    o operador em vez de fingir que salvou.
    """
    url = url or url_do_banco()

    if not _e_sqlite(url):
        return True

    if os.environ.get(VARIAVEL_PERSISTENTE) == "1":
        return True

    return not Path("/mount/src").exists()


@lru_cache(maxsize=None)
def _engine_para(url: str) -> Engine:
    """
    Engine única por URL.

    Em cache porque abrir engine a cada rerun do Streamlit criaria um
    pool novo a cada interação do operador. A chave do cache é a URL já
    resolvida, e não o argumento recebido: assim trocar a configuração
    não devolve um engine velho.
    """
    return create_engine(url, future=True, **_opcoes_de_conexao(url))


def obter_engine(url: str | None = None) -> Engine:
    """Engine do banco em vigor, ou de uma URL específica (teste)."""
    return _engine_para(url or url_do_banco())


def criar_tabelas(url: str | None = None) -> None:
    """
    Cria o que ainda não existe. Não altera tabela já criada.

    Atenção: só cria as tabelas cujo módulo já foi importado, porque é o
    import que as registra no Base.metadata. Quem chama é quem conhece
    as análises — o núcleo não pode importá-las.

    Mudança de estrutura em tabela existente vai exigir migração; por
    isso o payload dos cenários é versionado, para adiar esse momento.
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