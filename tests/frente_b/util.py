# -*- coding: utf-8 -*-
"""Helpers dos testes da Frente B (envelope da ponte e usuários de teste)."""
from __future__ import annotations

ADMIN_LOGIN = "admincentral"
ADMIN_SENHA = "admin9438"
SENHA_FORTE = "Senha@Forte2026"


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


def logar_admin(bridge):
    return ok(bridge.login(ADMIN_LOGIN, ADMIN_SENHA))


def logar_perfil(bridge, db, login, perfil, loja_id=1):
    assert db.adicionar_usuario(f"Teste {login}", login, SENHA_FORTE, perfil=perfil, loja_id=loja_id)[0]
    return ok(bridge.login(login, SENHA_FORTE))
