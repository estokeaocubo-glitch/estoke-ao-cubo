# -*- coding: utf-8 -*-
"""Tela Anota Tudo (anota_tudo_dialog): CRUD com concorrência otimista e dono da anotação."""
from __future__ import annotations

from tests.frente_c.conftest import falha, logar_perfil, ok

DESC = "Descrição com mais de dez caracteres"


def test_exige_login(bridge):
    for chamada in (lambda: bridge.anotacao_listar(), lambda: bridge.anotacao_criar({}), lambda: bridge.anotacao_editar(1, {}, 1), lambda: bridge.anotacao_excluir(1)):
        falha(chamada(), "NOT_AUTHENTICATED")


def test_sem_chave_recusado(bridge, isolated_db):
    logar_perfil(bridge, isolated_db, "vendedor")
    bridge._session._user["perfil"] = "sem_papel"
    falha(bridge.anotacao_listar(), "PERMISSION_DENIED")


def test_criar_listar_editar_excluir(admin):
    r = ok(admin.anotacao_criar({"titulo": "Comprar <b>café</b>", "descricao": DESC, "categoria": ""}))
    assert r["mensagem"] == "Anotação criada!"
    a = ok(admin.anotacao_listar())["anotacoes"][0]
    assert a["titulo"] == "Comprar <b>café</b>" and a["categoria"] == "Geral" and a["minha"] is True and a["version"] == 1
    ok(admin.anotacao_editar(a["id"], {"titulo": "Novo título", "descricao": DESC, "categoria": "Estoque"}, a["version"]))
    b = ok(admin.anotacao_listar())["anotacoes"][0]
    assert (b["titulo"], b["categoria"], b["version"]) == ("Novo título", "Estoque", 2)
    ok(admin.anotacao_excluir(a["id"]))
    assert ok(admin.anotacao_listar())["anotacoes"] == []


def test_validacoes(admin):
    assert "título" in falha(admin.anotacao_criar({"titulo": "ab", "descricao": DESC}), "INVALID_INPUT")["message"]
    assert "descrição" in falha(admin.anotacao_criar({"titulo": "Título", "descricao": "curta"}), "INVALID_INPUT")["message"]
    falha(admin.anotacao_criar("x"), "INVALID_INPUT")
    falha(admin.anotacao_excluir("x"), "INVALID_INPUT")
    assert falha(admin.anotacao_excluir(999), "INVALID_INPUT")["message"] == "Anotação não encontrada."


def test_conflito_de_versao(admin):
    ok(admin.anotacao_criar({"titulo": "Versão", "descricao": DESC}))
    a = ok(admin.anotacao_listar())["anotacoes"][0]
    ok(admin.anotacao_editar(a["id"], {"titulo": "Versão 2", "descricao": DESC}, 1))
    err = falha(admin.anotacao_editar(a["id"], {"titulo": "Versão 3", "descricao": DESC}, 1), "CONFLICT")
    assert err["message"].startswith("Erro de Concorrência: A anotação foi alterada por outro usuário")


def test_nao_edita_nem_exclui_anotacao_de_outro_usuario(bridge, isolated_db):
    logar_perfil(bridge, isolated_db, "gerente", "dono_nota")
    ok(bridge.anotacao_criar({"titulo": "Do gerente", "descricao": DESC}))
    aid = ok(bridge.anotacao_listar())["anotacoes"][0]["id"]
    ok(bridge.logout())
    logar_perfil(bridge, isolated_db, "vendedor", "outro_nota")
    lista = ok(bridge.anotacao_listar())["anotacoes"]
    assert lista[0]["minha"] is False
    falha(bridge.anotacao_editar(aid, {"titulo": "Hack", "descricao": DESC}, 1), "PERMISSION_DENIED")
    falha(bridge.anotacao_excluir(aid), "PERMISSION_DENIED")
