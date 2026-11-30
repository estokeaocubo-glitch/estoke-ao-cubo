# -*- coding: utf-8 -*-
"""Fixtures compartilhadas dos testes da Frente A (ponte real com Database isolado em tmp_path)."""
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


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    import database as db_mod
    import paths

    monkeypatch.setenv("ESTOKE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(paths, "get_app_data_path", lambda *p: _pasta(tmp_path, p))
    monkeypatch.setattr(db_mod, "get_app_data_path", lambda *p: _pasta(tmp_path, p))
    db = Database()
    yield db
    try:
        db.close()
    except Exception:
        pass


def _pasta(base, partes):
    alvo = base.joinpath(*partes)
    alvo.mkdir(parents=True, exist_ok=True) if partes else None
    return str(alvo)


@pytest.fixture
def bridge(isolated_db):
    b = EstokeBridge(db=isolated_db, update_fetcher=lambda _u: (_ for _ in ()).throw(ConnectionError("offline")))
    yield b
    b._shutdown()


def ok(res):
    assert res["ok"] is True, f"Esperava ok=True, veio {res!r}"
    assert res["error"] is None
    return res["data"]


def fail(res, code=None, trecho=None):
    assert res["ok"] is False, f"Esperava ok=False, veio {res!r}"
    assert res["data"] is None
    if code is not None:
        assert res["error"]["code"] == code, f"Esperava code={code}, veio {res!r}"
    if trecho is not None:
        assert trecho in res["error"]["message"], f"Mensagem sem {trecho!r}: {res!r}"
    return res["error"]


def login_perfil(bridge, db, perfil: str, loja_id: int = 1):
    """Cria e autentica um usuário do perfil informado (admin usa a conta padrão)."""
    if perfil == "admin":
        return ok(bridge.login(ADMIN_LOGIN, ADMIN_SENHA))
    login = f"{perfil}_fa{loja_id}"
    assert db.adicionar_usuario(f"{perfil} A", login, SENHA_FORTE, perfil=perfil, loja_id=loja_id)[0]
    return ok(bridge.login(login, SENHA_FORTE))


def criar_loja(db, nome: str = "Loja 2") -> int:
    with db._lock:
        cur = db.conn.execute("INSERT INTO lojas (nome, ativa, data_criacao) VALUES (?, 1, datetime('now'))", (nome,))
        db.conn.commit()
        return int(cur.lastrowid)


def inserir_produto(db, nome="Prod", qtd=10, preco=10.0, custo=5.0, categoria="Outro", loja_id=1, **extra) -> int:
    campos = {"nome": nome, "quantidade": qtd, "quantidade_inicial": qtd, "preco": preco, "preco_compra": custo,
              "categoria": categoria, "loja_id": loja_id, **extra}
    with db._lock:
        cur = db.conn.execute(
            f"INSERT INTO produtos ({', '.join(campos)}) VALUES ({', '.join('?' * len(campos))})", tuple(campos.values())
        )
        db.conn.commit()
        return int(cur.lastrowid)


def linha(db, sql, params=()):
    with db._lock:
        return db.conn.execute(sql, params).fetchall()
