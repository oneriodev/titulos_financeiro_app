"""
Testes da escolha do banco.

Importa aqui porque é a regra que decide se o app grava no arquivo local
ou no Postgres de produção — errar isso em silêncio faria o teste do
desenvolvedor escrever no histórico dos gestores.

Criar engine não abre conexão no SQLAlchemy, então o teste da URL do
Postgres não encosta no Neon.
"""

import pytest

from src.core.persistencia import sessao as modulo


@pytest.fixture(autouse=True)
def limpar_configuracao(monkeypatch):
    """
    Zera a configuração antes e depois de cada teste.

    Sem isso, a URL definida por um teste vazaria para o seguinte, já que
    ela vive em variável de módulo.
    """
    monkeypatch.delenv(modulo.VARIAVEL_URL, raising=False)
    monkeypatch.delenv(modulo.VARIAVEL_CAMINHO, raising=False)
    modulo.configurar_banco(None)
    yield
    modulo.configurar_banco(None)


URL_POSTGRES = "postgresql+psycopg://u:s@host-pooler.sa-east-1.aws.neon.tech/db"


def test_sem_configuracao_usa_sqlite():
    assert modulo.url_do_banco().startswith("sqlite:///")


def test_configurar_banco_define_a_url():
    modulo.configurar_banco(URL_POSTGRES)
    assert modulo.url_do_banco() == URL_POSTGRES


@pytest.mark.parametrize("vazio", [None, "", "   "])
def test_url_vazia_volta_para_o_sqlite(vazio):
    """Secrets sem a seção [banco] chega aqui como None ou texto vazio."""
    modulo.configurar_banco(vazio)
    assert modulo.url_do_banco().startswith("sqlite:///")


def test_variavel_de_ambiente_e_usada(monkeypatch):
    monkeypatch.setenv(modulo.VARIAVEL_URL, URL_POSTGRES)
    assert modulo.url_do_banco() == URL_POSTGRES


def test_configuracao_vence_a_variavel_de_ambiente(monkeypatch):
    monkeypatch.setenv(modulo.VARIAVEL_URL, "sqlite:///do-ambiente.db")
    modulo.configurar_banco(URL_POSTGRES)
    assert modulo.url_do_banco() == URL_POSTGRES


def test_sqlite_recebe_check_same_thread():
    opcoes = modulo._opcoes_de_conexao("sqlite:///x.db")
    assert opcoes["connect_args"]["check_same_thread"] is False


def test_postgres_nao_recebe_check_same_thread():
    """
    O argumento é exclusivo do driver do SQLite: passado ao psycopg, a
    conexão não abre.
    """
    opcoes = modulo._opcoes_de_conexao(URL_POSTGRES)
    assert "connect_args" not in opcoes
    assert opcoes["pool_pre_ping"] is True


def test_banco_externo_conta_como_persistente():
    """
    Com banco externo não há o que avisar: o dado não está no disco do
    container, então o aviso amarelo some sozinho.
    """
    assert modulo.armazenamento_persistente(URL_POSTGRES) is True


def test_sqlite_fora_do_cloud_conta_como_persistente(monkeypatch):
    monkeypatch.setenv(modulo.VARIAVEL_PERSISTENTE, "1")
    assert modulo.armazenamento_persistente("sqlite:///x.db") is True


def test_engine_fica_em_cache_por_url():
    primeiro = modulo.obter_engine(URL_POSTGRES)
    segundo = modulo.obter_engine(URL_POSTGRES)
    assert primeiro is segundo