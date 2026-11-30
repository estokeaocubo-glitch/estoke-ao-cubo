# -*- coding: utf-8 -*-
"""Tela Comandas (comandas_dialog) pela ponte real: abertas, histórico, editor de itens e aviso do Fechar."""
from __future__ import annotations

import pytest

from tests.frente_c.conftest import falha, logar_perfil, ok

METODOS = (
    lambda b: b.comanda_listar(),
    lambda b: b.comanda_nova("delivery"),
    lambda b: b.comanda_obter(1),
    lambda b: b.comanda_item_adicionar(1, {}),
    lambda b: b.comanda_item_avancar(1, 1),
    lambda b: b.comanda_item_remover(1, 1),
    lambda b: b.comanda_fechar(1),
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


def test_comanda_sem_mesa_itens_e_total(admin, produto):
    assert falha(admin.comanda_nova("mesa"), "INVALID_INPUT")["message"].startswith("Tipo de atendimento inválido")
    cid = ok(admin.comanda_nova("Balcao"))["comanda_id"]
    det = ok(admin.comanda_obter(cid))
    assert det["comanda"]["tipo"] == "balcão" and det["comanda"]["total"] == "0.00" and det["itens"] == []
    assert det["cardapio"][0]["preco"] == "7.50"

    det = ok(admin.comanda_item_adicionar(cid, {"produto_id": produto, "quantidade": "2", "observacao": "sem gelo"}))
    assert det["comanda"]["total"] == "15.00"
    item = det["itens"][0]
    assert item["subtotal"] == "15.00" and item["status"] == "Recebido" and item["proximo_status"] == "Preparando"

    # quantidade inválida cai em 1 (como no legado); zero é recusado
    assert ok(admin.comanda_item_adicionar(cid, {"produto_id": produto, "quantidade": "x"}))["comanda"]["total"] == "22.50"
    assert "maior que zero" in falha(admin.comanda_item_adicionar(cid, {"produto_id": produto, "quantidade": 0}), "INVALID_INPUT")["message"]
    assert falha(admin.comanda_item_adicionar(cid, {"produto_id": 9999}), "INVALID_INPUT")["message"] == "Produto não encontrado."
    falha(admin.comanda_item_adicionar(cid, "x"), "INVALID_INPUT")

    det = ok(admin.comanda_item_avancar(cid, item["id"]))
    assert det["itens"][0]["status"] == "Preparando"
    det = ok(admin.comanda_item_remover(cid, item["id"]))
    assert det["comanda"]["total"] == "7.50"
    assert falha(admin.comanda_item_remover(cid, item["id"]), "INVALID_INPUT")["message"] == "Item não encontrado."


def test_listas_abertas_e_historico(admin):
    cid = ok(admin.comanda_nova("retirada"))["comanda_id"]
    lista = ok(admin.comanda_listar())
    assert [c["id"] for c in lista["abertas"]] == [cid]
    assert lista["abertas"][0]["mesa_numero"] is None and lista["abertas"][0]["total"] == "0.00"
    assert cid in [c["id"] for c in lista["historico"]]


def test_fechar_comanda_com_pagamento_d5(admin, produto, isolated_db):
    """D5: fechar grava a venda pelo RestauranteService (fiscal/Outbox do PDV) e tira a comanda das abertas."""
    cid = ok(admin.comanda_nova("delivery"))["comanda_id"]
    ok(admin.comanda_item_adicionar(cid, {"produto_id": produto, "quantidade": "2"}))
    # entrada inválida
    assert falha(admin.comanda_fechar(cid, {"forma_pagamento": "Bitcoin"}), "INVALID_INPUT")
    assert falha(admin.comanda_fechar(cid, {"forma_pagamento": "Dinheiro", "desconto": 1.5}), "INVALID_INPUT")
    assert falha(admin.comanda_fechar(cid, {"forma_pagamento": "Misto", "pagamentos": {"dinheiro": "5.00"}}), "INVALID_INPUT")
    assert [c["id"] for c in ok(admin.comanda_listar())["abertas"]] == [cid]
    # Misto com taxa de 10%: 15.00 + 1.50 = 16.50
    res = ok(admin.comanda_fechar(cid, {
        "forma_pagamento": "Misto", "aplicar_taxa_10": True,
        "pagamentos": {"dinheiro": "10.00", "pix": "6.50"}, "emitir_nfce": False,
    }))
    assert res["total_final"] == "16.50" and res["taxa_servico"] == "1.50" and res["nfce"] is None
    assert ok(admin.comanda_listar())["abertas"] == []
    assert falha(admin.comanda_fechar(cid, {"forma_pagamento": "Dinheiro"}), "INVALID_INPUT")  # já fechada
    venda = isolated_db.conn.execute("SELECT COUNT(*) FROM vendas WHERE transacao_id = ?", (res["transacao_id"],)).fetchone()[0]
    assert venda >= 1


def test_comanda_de_mesa_mostra_numero(admin):
    ok(admin.mesa_criar({"quantidade": 1}))
    mesa = ok(admin.mesa_listar())["mesas"][0]
    cid = ok(admin.mesa_abrir_comanda(mesa["id"]))["comanda_id"]
    assert ok(admin.comanda_obter(cid))["comanda"]["mesa_numero"] == mesa["numero"]


def test_comanda_de_outra_loja_e_invisivel(admin, isolated_db, produto):
    cid = ok(admin.comanda_nova("balcao"))["comanda_id"]
    loja2 = isolated_db.adicionar_loja("Filial Comandas")
    ok(admin.set_loja_ativa(loja2))
    assert ok(admin.comanda_listar())["abertas"] == []
    assert falha(admin.comanda_obter(cid), "INVALID_INPUT")["message"] == "Comanda não encontrada."
    falha(admin.comanda_item_adicionar(cid, {"produto_id": produto}), "INVALID_INPUT")
    falha(admin.comanda_item_remover(cid, 1), "INVALID_INPUT")
    falha(admin.comanda_fechar(cid), "INVALID_INPUT")
