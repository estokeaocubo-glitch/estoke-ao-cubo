# -*- coding: utf-8 -*-
"""Tela Clientes (clientes_manager): CRUD, histórico de compras, fidelidade e permissões."""
from __future__ import annotations

import pytest

from tests.frente_c.conftest import falha, logar_perfil, ok


def test_exige_login(bridge):
    for chamada in (
        lambda: bridge.cliente_listar(),
        lambda: bridge.cliente_criar({"nome": "X"}),
        lambda: bridge.cliente_atualizar(1, {"nome": "X"}),
        lambda: bridge.cliente_remover(1),
        lambda: bridge.cliente_historico(1),
        lambda: bridge.cliente_fidelidade(),
    ):
        falha(chamada(), "NOT_AUTHENTICATED")


def test_criar_listar_atualizar_remover(admin):
    novo = ok(admin.cliente_criar({"nome": "  Maria Silva ", "contato": "11 9999-0000", "observacoes": "VIP"}))
    cid = novo["id"]
    lista = ok(admin.cliente_listar())["clientes"]
    assert [c["nome"] for c in lista] == ["Maria Silva"]
    assert lista[0]["contato"] == "11 9999-0000" and lista[0]["compras"] == 0

    ok(admin.cliente_atualizar(cid, {"nome": "Maria S.", "contato": "", "observacoes": "Nova"}))
    assert ok(admin.cliente_listar())["clientes"][0]["nome"] == "Maria S."

    ok(admin.cliente_remover(cid))
    assert ok(admin.cliente_listar())["clientes"] == []


def test_validacoes_com_mensagem_do_service(admin):
    err = falha(admin.cliente_criar({"nome": "   "}), "INVALID_INPUT")
    assert err["message"] == "Nome é obrigatório."
    falha(admin.cliente_criar("texto"), "INVALID_INPUT")
    falha(admin.cliente_atualizar(999, {"nome": "A"}), "INVALID_INPUT")
    falha(admin.cliente_remover("abc"), "INVALID_INPUT")
    falha(admin.cliente_remover(1.5), "INVALID_INPUT")
    assert falha(admin.cliente_historico(999), "INVALID_INPUT")["message"] == "Cliente não encontrado."


def test_historico_e_fidelidade(admin, isolated_db):
    cid = ok(admin.cliente_criar({"nome": "Joana"}))["id"]
    vazio = ok(admin.cliente_historico(cid))
    assert vazio["itens"] == [] and vazio["total_gasto"] == "0.00" and vazio["num_compras"] == 0

    cur = isolated_db.conn.cursor()
    cur.execute(
        "INSERT INTO vendas (produto_id, quantidade, valor_total, data_venda, lucro, forma_pagamento, cliente, status, desconto) "
        "VALUES (NULL, 2, 30.50, '2026-11-01T10:00:00', 10.25, 'PIX', 'Joana', 'Concluída', 0)"
    )
    cur.execute(
        "INSERT INTO vendas (produto_id, quantidade, valor_total, data_venda, lucro, forma_pagamento, cliente, status, desconto) "
        "VALUES (NULL, 1, 99.00, '2026-11-02T10:00:00', 1, 'Dinheiro', 'Joana', 'Cancelada', 0)"
    )
    isolated_db.conn.commit()

    hist = ok(admin.cliente_historico(cid))
    assert hist["num_compras"] == 1 and hist["total_gasto"] == "30.50"
    item = hist["itens"][0]
    assert item == {
        "data": "2026-11-01T10:00:00", "produto": "N/A", "quantidade": 2,
        "valor": "30.50", "lucro": "10.25", "pagamento": "PIX",
    }

    fid = ok(admin.cliente_fidelidade())
    assert fid["itens"][0]["nome"] == "Joana" and fid["itens"][0]["pontos"] == 0
    assert "100 pontos = R$ 10" in fid["regra"]


@pytest.mark.parametrize("perfil", ["vendedor", "caixa", "gerente"])
def test_perfis_com_chave_clientes_acessam(bridge, isolated_db, perfil):
    logar_perfil(bridge, isolated_db, perfil)
    ok(bridge.cliente_listar())


def test_sem_chave_clientes_recusado(bridge, isolated_db):
    logar_perfil(bridge, isolated_db, "vendedor")
    bridge._session._user["perfil"] = "sem_papel"
    for chamada in (lambda: bridge.cliente_listar(), lambda: bridge.cliente_criar({"nome": "A"}), lambda: bridge.cliente_fidelidade()):
        falha(chamada(), "PERMISSION_DENIED")
