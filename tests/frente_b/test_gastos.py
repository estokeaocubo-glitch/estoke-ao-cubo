# -*- coding: utf-8 -*-
"""Gastos (gasto_*): ações, validações do legado, permissão e loja da sessão."""
from __future__ import annotations

import datetime

from tests.frente_b.util import fail, logar_admin, logar_perfil, ok

HOJE = datetime.date.today().isoformat()


def test_sem_login_e_sem_permissao(bridge, isolated_db):
    fail(bridge.gasto_listar(), "NOT_AUTHENTICATED")
    fail(bridge.gasto_adicionar("10.00", HOJE), "NOT_AUTHENTICATED")
    fail(bridge.gasto_remover(1), "NOT_AUTHENTICATED")
    logar_perfil(bridge, isolated_db, "vend_gasto", "vendedor")
    fail(bridge.gasto_listar(), "PERMISSION_DENIED")
    fail(bridge.gasto_adicionar("10.00", HOJE), "PERMISSION_DENIED")
    fail(bridge.gasto_remover(1), "PERMISSION_DENIED")


def test_adicionar_listar_remover(bridge):
    logar_admin(bridge)
    estado = ok(bridge.gasto_listar())
    assert estado["gastos"] == [] and estado["total"] == "0.00"
    assert "Material" in estado["categorias"] and estado["hoje"] == HOJE

    res = ok(bridge.gasto_adicionar("1.234,50", HOJE, "Material", "Tecido"))
    assert res["mensagem"] == "Gasto registrado!" and res["valor"] == "1234.50"
    ok(bridge.gasto_adicionar("20", "2026-01-05", "", "", "Fixo"))

    estado = ok(bridge.gasto_listar())
    assert [g["valor"] for g in estado["gastos"]] == ["1234.50", "20.00"]  # mais recentes primeiro
    assert estado["gastos"][1]["categoria"] == "Outro" and estado["gastos"][1]["tipo"] == "Fixo"
    assert estado["total"] == "1254.50" and estado["quantidade"] == 2

    gid = estado["gastos"][0]["id"]
    assert ok(bridge.gasto_remover(gid))["mensagem"] == "Gasto removido."
    assert len(ok(bridge.gasto_listar())["gastos"]) == 1
    fail(bridge.gasto_remover(gid), "INVALID_INPUT", "Gasto não encontrado.")


def test_validacoes_com_mensagens_do_legado(bridge):
    logar_admin(bridge)
    fail(bridge.gasto_adicionar("", HOJE), "INVALID_INPUT", "Valor inválido.")
    fail(bridge.gasto_adicionar("abc", HOJE), "INVALID_INPUT", "Valor inválido.")
    fail(bridge.gasto_adicionar("nan", HOJE), "INVALID_INPUT", "Valor inválido.")
    fail(bridge.gasto_adicionar("inf", HOJE), "INVALID_INPUT", "Valor inválido.")
    fail(bridge.gasto_adicionar(12.5, HOJE), "INVALID_INPUT", "texto decimal")
    fail(bridge.gasto_adicionar("0", HOJE), "INVALID_INPUT", "maior que zero")
    fail(bridge.gasto_adicionar("-5", HOJE), "INVALID_INPUT", "maior que zero")
    fail(bridge.gasto_adicionar("10", "28/02/2026"), "INVALID_INPUT", "Data inválida. Use o formato YYYY-MM-DD")
    fail(bridge.gasto_adicionar("10", HOJE, "Material", "", "Qualquer"), "INVALID_INPUT", "Tipo de gasto inválido")
    fail(bridge.gasto_remover("x"), "INVALID_INPUT", "Gasto inválido.")
    assert ok(bridge.gasto_listar())["gastos"] == []


def test_loja_vem_da_sessao_e_isola_gastos(bridge, isolated_db):
    loja2 = isolated_db.adicionar_loja("Filial Gastos")
    logar_admin(bridge)
    # loja_id vindo do JS é descartado; o gasto cai na loja ativa da sessão
    ok(bridge.gasto_adicionar("10.00", HOJE, "Material", "Loja 1", loja_id=loja2))
    ok(bridge.set_loja_ativa(loja2))
    assert ok(bridge.gasto_listar())["gastos"] == []
    ok(bridge.gasto_adicionar("30.00", HOJE, "Aluguel", "Loja 2"))
    gid2 = ok(bridge.gasto_listar())["gastos"][0]["id"]
    ok(bridge.set_loja_ativa(1))
    estado = ok(bridge.gasto_listar())
    assert [g["descricao"] for g in estado["gastos"]] == ["Loja 1"]
    # não remove gasto de outra loja
    fail(bridge.gasto_remover(gid2), "INVALID_INPUT", "Gasto não encontrado.")


def test_aviso_de_truncamento_acima_de_300(bridge, isolated_db):
    logar_admin(bridge)
    for i in range(301):
        isolated_db.adicionar_gasto("2026-01-01", 1.0, "Outro", f"g{i}", tipo="Variável", loja_id=1)
    d = ok(bridge.gasto_listar())
    assert len(d["gastos"]) == 300 and d["quantidade"] == 301 and d["truncado"] is True and d["limite"] == 300
