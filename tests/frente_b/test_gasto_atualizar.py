# -*- coding: utf-8 -*-
"""D3: edição de gasto pela aba Gastos da LISTA (gasto_atualizar), com loja da sessão e validações."""
from __future__ import annotations

import urllib.request

import pytest

from bridge import EstokeBridge
from database import Database

SENHA = "Senha@Forte2026"


@pytest.fixture(autouse=True)
def _sem_rede(monkeypatch):
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(AssertionError("rede proibida")))


@pytest.fixture
def ponte(tmp_path, monkeypatch):
    import database as db_mod
    import paths

    monkeypatch.setenv("ESTOKE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(paths, "get_app_data_path", lambda *p: str(tmp_path.joinpath(*p)))
    monkeypatch.setattr(db_mod, "get_app_data_path", lambda *p: str(tmp_path.joinpath(*p)))
    db = Database()
    assert db.adicionar_usuario("Vend", "vend1", SENHA, perfil="vendedor", loja_id=1)[0]
    b = EstokeBridge(db=db, update_fetcher=lambda _u: (_ for _ in ()).throw(ConnectionError("offline")))
    yield b, db
    b._shutdown()
    db.close()


def _ok(res):
    assert res["ok"] is True, res
    return res["data"]


def test_atualizar_gasto_valida_e_grava(ponte):
    b, db = ponte
    assert b.gasto_atualizar(1, "10.00", "2026-11-01")["error"]["code"] == "NOT_AUTHENTICATED"
    _ok(b.login("admincentral", "admin9438"))
    _ok(b.gasto_adicionar("10.00", "2026-11-01", "Material", "Fita", "Variável"))
    gid = _ok(b.gasto_listar())["gastos"][0]["id"]
    res = _ok(b.gasto_atualizar(gid, "12.50", "2026-11-02", "Aluguel", "Ajuste", "Fixo"))
    assert res["mensagem"] == "Gasto atualizado!" and res["valor"] == "12.50"
    g = _ok(b.gasto_listar())["gastos"][0]
    assert (g["valor"], g["data"], g["categoria"], g["descricao"], g["tipo"]) == ("12.50", "2026-11-02", "Aluguel", "Ajuste", "Fixo")
    assert b.gasto_atualizar(gid, "12.50", "02/11/2026")["error"]["message"].startswith("Data inválida")
    assert b.gasto_atualizar(gid, "abc", "2026-11-02")["error"]["code"] == "INVALID_INPUT"
    assert b.gasto_atualizar(gid, "1", "2026-11-02", "", "", "Mensal")["error"]["code"] == "INVALID_INPUT"
    assert b.gasto_atualizar(9999, "1", "2026-11-02")["error"]["message"] == "Gasto não encontrado."


def test_gasto_de_outra_loja_nao_e_editado(ponte):
    b, db = ponte
    _ok(b.login("admincentral", "admin9438"))
    db.adicionar_gasto("2026-11-01", 5.0, "Outro", "Loja 2", loja_id=2)
    gid = db.conn.execute("SELECT id FROM gastos WHERE descricao = 'Loja 2'").fetchone()[0]
    assert b.gasto_atualizar(gid, "1.00", "2026-11-01")["error"]["message"] == "Gasto não encontrado."


def test_perfil_sem_chave_gastos_recusado(ponte):
    b, _db = ponte
    _ok(b.login("vend1", SENHA))
    assert b.gasto_atualizar(1, "1.00", "2026-11-01")["error"]["code"] == "PERMISSION_DENIED"
