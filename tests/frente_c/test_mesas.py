# -*- coding: utf-8 -*-
"""Tela Mesas (mesas_manager): criar, listar por loja, remover e abrir/ver comanda."""
from __future__ import annotations

import pytest

from tests.frente_c.conftest import falha, logar_perfil, ok


def test_exige_login(bridge):
    for chamada in (lambda: bridge.mesa_listar(), lambda: bridge.mesa_criar({}), lambda: bridge.mesa_remover(1), lambda: bridge.mesa_abrir_comanda(1)):
        falha(chamada(), "NOT_AUTHENTICATED")


@pytest.mark.parametrize("perfil", ["vendedor", "caixa"])
def test_sem_chave_mesas_recusado(bridge, isolated_db, perfil):
    logar_perfil(bridge, isolated_db, perfil)
    for chamada in (lambda: bridge.mesa_listar(), lambda: bridge.mesa_criar({"quantidade": 1}), lambda: bridge.mesa_remover(1), lambda: bridge.mesa_abrir_comanda(1)):
        falha(chamada(), "PERMISSION_DENIED")


def test_gerente_acessa(bridge, isolated_db):
    logar_perfil(bridge, isolated_db, "gerente")
    ok(bridge.mesa_listar())


def test_criar_listar_remover(admin):
    r = ok(admin.mesa_criar({"quantidade": "3", "capacidade": "6", "area": "Varanda"}))
    assert r["criadas"] == 3 and r["mensagem"] == "3 mesa(s) criada(s)."
    dados = ok(admin.mesa_listar())
    assert [m["numero"] for m in dados["mesas"]] == [1, 2, 3]
    assert all(m["area"] == "Varanda" and m["capacidade"] == 6 and m["status"] == "livre" for m in dados["mesas"])
    assert "Salão" in dados["areas"]
    ok(admin.mesa_remover(dados["mesas"][0]["id"]))
    assert len(ok(admin.mesa_listar())["mesas"]) == 2


def test_validacoes(admin):
    assert "maior que zero" in falha(admin.mesa_criar({"quantidade": 0}), "INVALID_INPUT")["message"]
    assert "maior que zero" in falha(admin.mesa_criar({"quantidade": 1, "capacidade": 0}), "INVALID_INPUT")["message"]
    assert "máxima" in falha(admin.mesa_criar({"quantidade": 101}), "INVALID_INPUT")["message"].lower()
    assert "Área inválida" in falha(admin.mesa_criar({"quantidade": 1, "area": "Telhado"}), "INVALID_INPUT")["message"]
    falha(admin.mesa_criar("x"), "INVALID_INPUT")
    # fallback do legado: quantidade/capacidade não numéricas viram 1 e 4
    assert ok(admin.mesa_criar({"quantidade": "abc", "capacidade": ""}))["criadas"] == 1
    assert ok(admin.mesa_listar())["mesas"][0]["capacidade"] == 4
    assert falha(admin.mesa_remover(999), "INVALID_INPUT")["message"] == "Mesa não encontrada."
    falha(admin.mesa_remover("x"), "INVALID_INPUT")


def test_abrir_e_ver_comanda(admin):
    ok(admin.mesa_criar({"quantidade": 1}))
    mesa = ok(admin.mesa_listar())["mesas"][0]
    aberta = ok(admin.mesa_abrir_comanda(mesa["id"]))
    assert aberta["nova"] is True
    mesa2 = ok(admin.mesa_listar())["mesas"][0]
    assert mesa2["status"] == "ocupada" and mesa2["comanda_id"] == aberta["comanda_id"]
    ver = ok(admin.mesa_abrir_comanda(mesa["id"]))
    assert ver == {"comanda_id": aberta["comanda_id"], "nova": False}


def test_mesa_de_outra_loja_e_invisivel(admin, isolated_db):
    loja2 = isolated_db.adicionar_loja("Filial Mesas")
    ok(admin.mesa_criar({"quantidade": 1, "loja_id": loja2}))  # loja_id do JS é ignorado
    mesa = ok(admin.mesa_listar())["mesas"][0]
    ok(admin.set_loja_ativa(loja2))
    assert ok(admin.mesa_listar())["mesas"] == []
    assert falha(admin.mesa_remover(mesa["id"]), "INVALID_INPUT")["message"] == "Mesa não encontrada."
    assert falha(admin.mesa_abrir_comanda(mesa["id"]), "INVALID_INPUT")["message"] == "Mesa não encontrada."
