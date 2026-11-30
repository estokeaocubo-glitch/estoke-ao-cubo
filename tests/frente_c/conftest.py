# -*- coding: utf-8 -*-
"""Fixtures da Frente C: banco isolado em tmp_path, ponte real e sem rede."""
from __future__ import annotations

import urllib.request

import pytest

from bridge import EstokeBridge
from database import Database

ADMIN_LOGIN = "admincentral"
ADMIN_SENHA = "admin9438"
SENHA_FORTE = "Senha@Forte2026"


@pytest.fixture(autouse=True)
def _bloquear_urlopen(monkeypatch):
    def _bloqueado(*_args, **_kwargs):
        raise AssertionError("Chamada HTTP real via urlopen proibida durante os testes!")

    monkeypatch.setattr(urllib.request, "urlopen", _bloqueado)


def ok(res):
    assert res["ok"] is True, f"Esperava ok=True, veio {res!r}"
    assert res["error"] is None
    return res["data"]


def falha(res, code=None):
    assert res["ok"] is False, f"Esperava ok=False, veio {res!r}"
    assert res["data"] is None
    if code is not None:
        assert res["error"]["code"] == code, f"Esperava code={code}, veio {res!r}"
    return res["error"]


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    import database as db_mod
    import paths

    monkeypatch.setenv("ESTOKE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(paths, "get_app_data_path", lambda *p: str(tmp_path.joinpath(*p)))
    monkeypatch.setattr(db_mod, "get_app_data_path", lambda *p: str(tmp_path.joinpath(*p)))
    db = Database()
    yield db
    try:
        db.close()
    except Exception:
        pass


@pytest.fixture
def bridge(isolated_db):
    b = EstokeBridge(db=isolated_db, update_fetcher=lambda _u: (_ for _ in ()).throw(ConnectionError("offline")))
    yield b
    b._shutdown()


@pytest.fixture
def admin(bridge):
    """Ponte já logada como admin padrão."""
    ok(bridge.login(ADMIN_LOGIN, ADMIN_SENHA))
    return bridge


def logar_perfil(bridge, db, perfil, login=None, loja_id=1):
    """Cria um usuário do perfil dado e entra com ele."""
    login = login or f"u_{perfil}"
    assert db.adicionar_usuario(f"Teste {perfil}", login, SENHA_FORTE, perfil=perfil, loja_id=loja_id)[0]
    ok(bridge.login(login, SENHA_FORTE))
    return bridge
