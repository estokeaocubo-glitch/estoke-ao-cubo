# -*- coding: utf-8 -*-
"""Tela Vendedores (vendedores_dialog): equipe por loja, turno, desativação e desempenho de 30 dias."""
from __future__ import annotations

import datetime

import pytest

from tests.frente_c.conftest import falha, logar_perfil, ok


def test_exige_login(bridge):
    for chamada in (
        lambda: bridge.vendedor_listar(),
        lambda: bridge.vendedor_criar({"nome": "A"}),
        lambda: bridge.vendedor_desativar(1),
        lambda: bridge.vendedor_desempenho(),
    ):
        falha(chamada(), "NOT_AUTHENTICATED")


@pytest.mark.parametrize("perfil", ["vendedor", "caixa"])
def test_perfis_sem_chave_vendedores_recusados(bridge, isolated_db, perfil):
    logar_perfil(bridge, isolated_db, perfil)
    for chamada in (
        lambda: bridge.vendedor_listar(),
        lambda: bridge.vendedor_criar({"nome": "A"}),
        lambda: bridge.vendedor_desativar(1),
        lambda: bridge.vendedor_desempenho(),
    ):
        falha(chamada(), "PERMISSION_DENIED")


def test_gerente_acessa(bridge, isolated_db):
    logar_perfil(bridge, isolated_db, "gerente")
    ok(bridge.vendedor_listar())


def test_criar_listar_desativar_com_padroes(admin):
    ok(admin.vendedor_criar({"nome": " Ana ", "horario_inicio": "", "horario_fim": "", "comissao": "3,5"}))
    dados = ok(admin.vendedor_listar())
    v = dados["vendedores"][0]
    assert (v["nome"], v["horario_inicio"], v["horario_fim"], v["comissao"]) == ("Ana", "08:00", "18:00", "3.50")
    ok(admin.vendedor_desativar(v["id"]))
    assert ok(admin.vendedor_listar())["vendedores"] == []


def test_validacoes(admin):
    assert falha(admin.vendedor_criar({"nome": " "}), "INVALID_INPUT")["message"] == "Informe o nome."
    assert "HH:MM" in falha(admin.vendedor_criar({"nome": "A", "horario_inicio": "25:00"}), "INVALID_INPUT")["message"]
    assert "HH:MM" in falha(admin.vendedor_criar({"nome": "A", "horario_fim": "8h"}), "INVALID_INPUT")["message"]
    assert falha(admin.vendedor_criar({"nome": "A", "comissao": "abc"}), "INVALID_INPUT")["message"] == "Comissão inválida."
    assert falha(admin.vendedor_criar({"nome": "A", "comissao": "-1"}), "INVALID_INPUT")["message"] == "Comissão não pode ser negativa."
    falha(admin.vendedor_criar({"nome": "A", "comissao": 5.0}), "INVALID_INPUT")
    falha(admin.vendedor_criar("A"), "INVALID_INPUT")
    assert falha(admin.vendedor_desativar(999), "INVALID_INPUT")["message"] == "Vendedor não encontrado."
    falha(admin.vendedor_desativar("x"), "INVALID_INPUT")
    falha(admin.vendedor_desempenho(0), "INVALID_INPUT")
    falha(admin.vendedor_desempenho(9999), "INVALID_INPUT")


def test_loja_vem_da_sessao_e_isola_a_equipe(admin, isolated_db):
    loja2 = isolated_db.adicionar_loja("Filial Vendedores")
    # loja_id vindo do JS é ignorado: o vendedor nasce na loja ativa da sessão (1)
    ok(admin.vendedor_criar({"nome": "Da Matriz", "loja_id": loja2}))
    ok(admin.set_loja_ativa(loja2))
    ok(admin.vendedor_criar({"nome": "Da Filial"}))
    nomes_filial = {v["nome"] for v in ok(admin.vendedor_listar())["vendedores"]}
    assert nomes_filial == {"Da Filial"}
    vid_matriz = next(r["id"] for r in isolated_db.listar_vendedores().to_dict("records") if r["nome"] == "Da Matriz")
    assert falha(admin.vendedor_desativar(vid_matriz), "INVALID_INPUT")["message"] == "Vendedor não encontrado."
    ok(admin.set_loja_ativa(1))
    assert {v["nome"] for v in ok(admin.vendedor_listar())["vendedores"]} == {"Da Matriz"}


def test_no_turno_agora(admin):
    ok(admin.vendedor_criar({"nome": "Sempre", "horario_inicio": "00:00", "horario_fim": "23:59"}))
    if datetime.datetime.now().strftime("%H:%M") < "23:59":
        assert ok(admin.vendedor_listar())["no_turno"] == "Sempre"


def test_desempenho_com_comissao(admin, isolated_db):
    ok(admin.vendedor_criar({"nome": "Ana", "comissao": "10"}))
    agora = datetime.datetime.now().isoformat()
    antiga = (datetime.datetime.now() - datetime.timedelta(days=90)).isoformat()
    cur = isolated_db.conn.cursor()
    for valor, lucro, data, status in (
        (100.0, 40.0, agora, "Concluída"),
        (50.0, 20.0, agora, "Concluída"),
        (999.0, 1.0, antiga, "Concluída"),
        (77.0, 7.0, agora, "Cancelada"),
    ):
        cur.execute(
            "INSERT INTO vendas (produto_id, quantidade, valor_total, data_venda, lucro, forma_pagamento, cliente, status, desconto, vendedor, loja_id) "
            "VALUES (NULL, 1, ?, ?, ?, 'PIX', 'X', ?, 0, 'Ana', 1)",
            (valor, data, lucro, status),
        )
    isolated_db.conn.commit()
    res = ok(admin.vendedor_desempenho())
    assert res["dias"] == 30 and len(res["itens"]) == 1
    item = res["itens"][0]
    assert item["vendedor"] == "Ana" and item["total_vendido"] == "150.00" and item["total_lucro"] == "60.00"
    assert item["comissao_pct"] == "10.00" and item["comissao_valor"] == "15.00"
    # usar "90" dias inclui a venda antiga
    assert ok(admin.vendedor_desempenho("120"))["itens"][0]["total_vendido"] == "1149.00"
