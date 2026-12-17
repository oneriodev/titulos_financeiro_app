"""
Testes do controle de acesso.

Testa _validar, que é função privada, porque é ela que decide o que vai
para o session_state — e é justamente essa decisão que precisa de trava
automática. Um teste que só olhasse a interface pública não pegaria um
hash vazando para a sessão.

Nenhuma senha real aparece aqui: o hash é gerado no próprio teste, a
partir de um texto inventado.
"""

import pytest

from src.core.ui import auth


@pytest.fixture
def credenciais_falsas(monkeypatch):
    """
    Substitui a leitura dos secrets por um dicionário do teste.

    Assim o teste não depende de .streamlit/secrets.toml existir, o que
    deixaria o resultado diferente na sua máquina e no CI.
    """
    credenciais = {
        "ana": {
            "senha_hash": auth.gerar_hash("senha-de-teste"),
            "nome": "Ana Teste",
            "papel": "Financeiro",
        }
    }
    monkeypatch.setattr(auth, "_buscar_credenciais", lambda: credenciais)
    return credenciais


def test_senha_correta_autentica(credenciais_falsas):
    dados = auth._validar("ana", "senha-de-teste")
    assert dados is not None
    assert dados["usuario"] == "ana"
    assert dados["nome"] == "Ana Teste"


def test_usuario_aceita_maiuscula_e_espaco(credenciais_falsas):
    """O login normaliza; a senha não."""
    assert auth._validar("  ANA  ", "senha-de-teste") is not None


def test_senha_errada_nao_autentica(credenciais_falsas):
    assert auth._validar("ana", "outra-senha") is None


def test_usuario_inexistente_nao_autentica(credenciais_falsas):
    assert auth._validar("joao", "senha-de-teste") is None


def test_hash_nao_vai_para_a_sessao(credenciais_falsas):
    """
    A trava do achado: o que volta de _validar é o que entra no
    session_state, e o hash não pode estar lá.
    """
    dados = auth._validar("ana", "senha-de-teste")
    assert "senha_hash" not in dados
    assert auth.gerar_hash("senha-de-teste") not in dados.values()


def test_sem_credenciais_configuradas_nao_autentica(monkeypatch):
    monkeypatch.setattr(auth, "_buscar_credenciais", lambda: None)
    assert auth._validar("ana", "senha-de-teste") is None