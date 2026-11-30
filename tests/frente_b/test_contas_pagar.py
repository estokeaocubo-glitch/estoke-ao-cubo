# -*- coding: utf-8 -*-
"""Contas a pagar (conta_pagar_*): ações, validações, permissão e loja da sessão."""
from __future__ import annotations

import datetime

from tests.frente_b.util import fail, logar_admin, logar_perfil, ok

HOJE = datetime.date.today()
FUTURO = (HOJE + datetime.timedelta(days=10)).isoformat()


def test_sem_login_e_sem_permissao(bridge, isolated_db):
    fail(bridge.conta_pagar_listar(), "NOT_AUTHENTICATED")
    fail(bridge.conta_pagar_criar("x", "1", FUTURO), "NOT_AUTHENTICATED")
    logar_perfil(bridge, isolated_db, "vend_cp", "vendedor")
    fail(bridge.conta_pagar_listar(), "PERMISSION_DENIED")
    fail(bridge.conta_pagar_criar("x", "1", FUTURO), "PERMISSION_DENIED")
    fail(bridge.conta_pagar_pagar(1), "PERMISSION_DENIED")
    fail(bridge.conta_pagar_cancelar(1), "PERMISSION_DENIED")


def test_criar_listar_pagar_gera_gasto(bridge, isolated_db):
    logar_admin(bridge)
    assert ok(bridge.conta_pagar_listar())["contas"] == []
    res = ok(bridge.conta_pagar_criar("Luz", "300,00", FUTURO, None, "", "3", "obs"))
    assert res["mensagem"] == "Conta registrada!" and res["parcelas"] == 3
    estado = ok(bridge.conta_pagar_listar("Pendente"))
    assert [c["parcela_texto"] for c in estado["contas"]] == ["1/3", "2/3", "3/3"]
    assert estado["total_pendente"] == "300.00" and estado["contas"][0]["valor"] == "100.00"
    cid = estado["contas"][0]["id"]
    assert ok(bridge.conta_pagar_pagar(cid))["mensagem"] == "Conta quitada com sucesso!"
    assert len(ok(bridge.gasto_listar())["gastos"]) == 1  # quitação lança o gasto
    pend = ok(bridge.conta_pagar_listar("Pendente"))
    assert len(pend["contas"]) == 2 and pend["total_pendente"] == "200.00"
    assert len(ok(bridge.conta_pagar_listar("Pago"))["contas"]) == 1
    assert len(ok(bridge.conta_pagar_listar("Todos"))["contas"]) == 3
    # pagar de novo não duplica o gasto
    fail(bridge.conta_pagar_pagar(cid), "INVALID_INPUT", "Só contas pendentes")
    assert len(ok(bridge.gasto_listar())["gastos"]) == 1
    outro = pend["contas"][0]["id"]
    ok(bridge.conta_pagar_cancelar(outro))
    fail(bridge.conta_pagar_cancelar(outro), "INVALID_INPUT", "Só contas pendentes")


def test_fornecedor_e_validacoes(bridge, isolated_db):
    logar_admin(bridge)
    fail(bridge.conta_pagar_criar("", "10", FUTURO), "INVALID_INPUT", "Preencha a descrição.")
    fail(bridge.conta_pagar_criar("a", "abc", FUTURO), "INVALID_INPUT", "Valor inválido.")
    fail(bridge.conta_pagar_criar("a", "10", "31/12/2026"), "INVALID_INPUT", "Data de vencimento inválida (use AAAA-MM-DD).")
    fail(bridge.conta_pagar_criar("a", "10", FUTURO, None, "Outro", "0"), "INVALID_INPUT", "parcelas")
    fail(bridge.conta_pagar_criar("a", "10", FUTURO, None, "Outro", "x"), "INVALID_INPUT", "parcelas")
    fail(bridge.conta_pagar_criar("a", "10", FUTURO, 9999), "INVALID_INPUT", "Fornecedor inválido.")
    fail(bridge.conta_pagar_criar("a", 10.0, FUTURO), "INVALID_INPUT", "texto decimal")
    fail(bridge.conta_pagar_listar("Qualquer"), "INVALID_INPUT", "Filtro")
    fail(bridge.conta_pagar_pagar("x"), "INVALID_INPUT", "Selecione uma conta.")
    fail(bridge.conta_pagar_pagar(999), "INVALID_INPUT", "Conta não encontrada.")
    isolated_db.adicionar_fornecedor("Forn Teste", "11999990000", "Tecido")
    forn = ok(bridge.conta_pagar_listar())["fornecedores"]
    assert forn
    ok(bridge.conta_pagar_criar("Com forn", "10", FUTURO, forn[0]["id"]))
    assert ok(bridge.conta_pagar_listar())["contas"][0]["fornecedor_nome"] == forn[0]["nome"]


def test_vencida_e_loja_da_sessao(bridge, isolated_db):
    loja2 = isolated_db.adicionar_loja("Filial CP")
    logar_admin(bridge)
    ok(bridge.conta_pagar_criar("Atrasada", "10", (HOJE - datetime.timedelta(days=2)).isoformat(), loja_id=loja2))
    estado = ok(bridge.conta_pagar_listar())
    assert estado["contas"][0]["vencida"] is True
    cid = estado["contas"][0]["id"]
    ok(bridge.set_loja_ativa(loja2))
    assert ok(bridge.conta_pagar_listar())["contas"] == []
    fail(bridge.conta_pagar_pagar(cid), "INVALID_INPUT", "Conta não encontrada.")
    fail(bridge.conta_pagar_cancelar(cid), "INVALID_INPUT", "Conta não encontrada.")
