# -*- coding: utf-8 -*-
"""
D4 do Marco 4: seleção de arquivo/pasta devolve identificador opaco (TTL, preso à sessão);
o caminho só existe no Python e caminho cru vindo do JS é recusado.
"""
from __future__ import annotations

import urllib.request

import pytest

from bridge import EstokeBridge
from database import Database

SENHA = "Senha@Forte2026"


@pytest.fixture(autouse=True)
def _bloquear_urlopen(monkeypatch):
    def _bloqueado(*_a, **_k):
        raise AssertionError("Chamada HTTP real via urlopen proibida durante os testes!")

    monkeypatch.setattr(urllib.request, "urlopen", _bloqueado)


@pytest.fixture
def ponte(tmp_path, monkeypatch):
    import database as db_mod
    import paths

    monkeypatch.setenv("ESTOKE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(paths, "get_app_data_path", lambda *p: str(tmp_path.joinpath(*p)))
    monkeypatch.setattr(db_mod, "get_app_data_path", lambda *p: str(tmp_path.joinpath(*p)))
    db = Database()
    assert db.adicionar_usuario("Op 1", "op1", SENHA, perfil="caixa", loja_id=1)[0]
    assert db.adicionar_usuario("Op 2", "op2", SENHA, perfil="caixa", loja_id=1)[0]
    b = EstokeBridge(db=db, update_fetcher=lambda _u: (_ for _ in ()).throw(ConnectionError("offline")))
    relogio = [1000.0]
    b._session._clock = lambda: relogio[0]
    b._relogio = relogio

    class _JanelaFalsa:
        retorno = (r"C:\dados\produtos.csv",)

        def create_file_dialog(self, *_a, **_k):
            return self.retorno

    b._window = _JanelaFalsa()
    yield b
    b._shutdown()
    db.close()


def _ok(res):
    assert res["ok"] is True, res
    return res["data"]


def _codigo(res):
    assert res["ok"] is False, res
    return res["error"]["code"]


def test_sem_login_nao_seleciona(ponte):
    assert _codigo(ponte.selecionar_arquivo("csv")) == "NOT_AUTHENTICATED"
    assert _codigo(ponte.selecionar_pasta()) == "NOT_AUTHENTICATED"


def test_devolve_identificador_opaco_sem_caminho(ponte):
    _ok(ponte.login("op1", SENHA))
    dados = _ok(ponte.selecionar_arquivo(["csv"]))
    assert dados["id"].startswith("arq_") and dados["nome"] == "produtos.csv"
    assert "dados" not in str(dados) and ":\\" not in str(dados)  # caminho nunca vai para o JS
    assert ponte._arquivos().resolver(dados["id"], "arquivo") == r"C:\dados\produtos.csv"


def test_caminho_cru_vindo_do_js_e_recusado(ponte):
    _ok(ponte.login("op1", SENHA))
    for valor in (r"C:\dados\produtos.csv", "/etc/passwd", "..\\..\\x.csv", "arq_curto", None, 123):
        with pytest.raises(PermissionError):
            ponte._arquivos().resolver(valor, "arquivo")


def test_identificador_preso_ao_usuario_tipo_e_ttl(ponte):
    _ok(ponte.login("op1", SENHA))
    ident = _ok(ponte.selecionar_arquivo("csv"))["id"]
    with pytest.raises(PermissionError):
        ponte._arquivos().resolver(ident, "pasta")  # tipo errado
    _ok(ponte.logout())
    _ok(ponte.login("op2", SENHA))
    with pytest.raises(PermissionError):
        ponte._arquivos().resolver(ident, "arquivo")  # logout limpou e outro usuário não usa
    ident2 = _ok(ponte.selecionar_arquivo("csv"))["id"]
    ponte._relogio[0] += 601  # TTL de 10 min
    with pytest.raises(PermissionError):
        ponte._arquivos().resolver(ident2, "arquivo")


def test_tipos_invalidos_e_cancelamento(ponte):
    _ok(ponte.login("op1", SENHA))
    assert _codigo(ponte.selecionar_arquivo("exe")) == "INVALID_INPUT"
    assert _codigo(ponte.selecionar_arquivo([])) == "INVALID_INPUT"
    ponte._window.retorno = None
    assert _ok(ponte.selecionar_arquivo("csv")) is None
    ponte._window.retorno = (r"C:\fotos",)
    pasta = _ok(ponte.selecionar_pasta())
    assert pasta["tipo"] == "pasta" and pasta["nome"] == "fotos"
    assert ponte._arquivos().resolver(pasta["id"], "pasta") == r"C:\fotos"
