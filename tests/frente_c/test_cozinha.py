# -*- coding: utf-8 -*-
"""Tela Cozinha (cozinha_dialog) pela ponte real: colunas, avanço de status e isolamento por loja."""
from __future__ import annotations

import pytest

from tests.frente_c.conftest import falha, logar_perfil, ok

METODOS = (
    lambda b: b.cozinha_listar(),
    lambda b: b.cozinha_avancar(1),
)


@pytest.fixture
def produto(isolated_db):
    isolated_db.adicionar_produto("Suco de Laranja", 10, 7.5, "Bebidas")
    return int(isolated_db.listar_produtos_vendaveis().iloc[0]["id"])


def test_exige_login(bridge):
    for chamada in METODOS:
        falha(chamada(bridge), "NOT_AUTHENTICATED")


@pytest.mark.parametrize("perfil", ["vendedor", "caixa"])
def test_sem_chave_mesas_recusado(bridge, isolated_db, perfil):
    logar_perfil(bridge, isolated_db, perfil)
    for chamada in METODOS:
        falha(chamada(bridge), "PERMISSION_DENIED")


def test_cozinha_fluxo_e_loja(admin, isolated_db, produto):
    cid = ok(admin.comanda_nova("delivery"))["comanda_id"]
    ok(admin.comanda_item_adicionar(cid, {"produto_id": produto, "quantidade": 3, "observacao": "gelada"}))
    dados = ok(admin.cozinha_listar())
    assert dados["colunas"] == ["Recebido", "Preparando", "Pronto"]
    item = dados["itens"][0]
    assert item["status"] == "Recebido" and item["local"] == "Delivery" and item["quantidade"] == 3 and item["observacao"] == "gelada"
    assert item["proximo_status"] == "Preparando" and len(item["hora"]) == 5

    assert ok(admin.cozinha_avancar(item["id"]))["status"] == "Preparando"
    assert ok(admin.cozinha_listar())["itens"][0]["status"] == "Preparando"
    # outra loja não enxerga nem avança o item
    loja2 = isolated_db.adicionar_loja("Filial Cozinha")
    ok(admin.set_loja_ativa(loja2))
    assert ok(admin.cozinha_listar())["itens"] == []
    assert falha(admin.cozinha_avancar(item["id"]), "INVALID_INPUT")["message"] == "Item não encontrado."
    falha(admin.cozinha_avancar("x"), "INVALID_INPUT")
    ok(admin.set_loja_ativa(1))
    # Preparando -> Pronto: o legado só lista Recebido/Preparando, então o item sai do painel
    assert ok(admin.cozinha_avancar(item["id"]))["status"] == "Pronto"
    assert ok(admin.cozinha_listar())["itens"] == []
