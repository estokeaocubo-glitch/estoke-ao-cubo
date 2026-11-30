# -*- coding: utf-8 -*-
"""Saldo (saldo_*): entrada manual, validações do legado, permissão e loja da sessão."""
from __future__ import annotations

import datetime

from tests.frente_b.util import fail, logar_admin, logar_perfil, ok


def test_sem_login_e_sem_permissao(bridge, isolated_db):
    fail(bridge.saldo_obter(), "NOT_AUTHENTICATED")
    fail(bridge.saldo_adicionar_entrada("10"), "NOT_AUTHENTICATED")
    logar_perfil(bridge, isolated_db, "vend_saldo", "vendedor")
    fail(bridge.saldo_obter(), "PERMISSION_DENIED")
    fail(bridge.saldo_adicionar_entrada("10"), "PERMISSION_DENIED")


def test_entrada_atualiza_saldo_e_historico(bridge):
    logar_admin(bridge)
    assert ok(bridge.saldo_obter()) == {"saldo": "0.00", "entradas": []}
    res = ok(bridge.saldo_adicionar_entrada("1.000,00", "Venda de produtos"))
    assert res["mensagem"] == "Saldo adicionado!" and res["saldo"] == "1000.00" and res["valor"] == "1000.00"
    res = ok(bridge.saldo_adicionar_entrada("250.5", ""))
    assert res["saldo"] == "1250.50"
    estado = ok(bridge.saldo_obter())
    assert estado["saldo"] == "1250.50"
    assert [e["descricao"] for e in estado["entradas"]] == ["Entrada Manual", "Venda de produtos"]


def test_gasto_abate_do_saldo(bridge):
    logar_admin(bridge)
    ok(bridge.saldo_adicionar_entrada("100"))
    ok(bridge.gasto_adicionar("40", datetime.date.today().isoformat(), "Material"))
    assert ok(bridge.saldo_obter())["saldo"] == "60.00"


def test_validacoes_com_mensagens_do_legado(bridge):
    logar_admin(bridge)
    fail(bridge.saldo_adicionar_entrada(""), "INVALID_INPUT", "Digite um valor.")
    fail(bridge.saldo_adicionar_entrada("   "), "INVALID_INPUT", "Digite um valor.")
    fail(bridge.saldo_adicionar_entrada("abc"), "INVALID_INPUT", "Valor inválido. Use vírgula ou ponto como separador decimal.")
    fail(bridge.saldo_adicionar_entrada("1e999999"), "INVALID_INPUT")
    fail(bridge.saldo_adicionar_entrada(10.0), "INVALID_INPUT", "texto decimal")
    fail(bridge.saldo_adicionar_entrada("0"), "INVALID_INPUT", "maior que zero")
    fail(bridge.saldo_adicionar_entrada("-3"), "INVALID_INPUT", "maior que zero")
    assert ok(bridge.saldo_obter())["saldo"] == "0.00"


def test_loja_da_sessao(bridge, isolated_db):
    loja2 = isolated_db.adicionar_loja("Filial Saldo")
    logar_admin(bridge)
    ok(bridge.saldo_adicionar_entrada("50", "L1", loja_id=loja2))
    ok(bridge.set_loja_ativa(loja2))
    assert ok(bridge.saldo_obter())["saldo"] == "0.00"
    ok(bridge.saldo_adicionar_entrada("7", "L2"))
    ok(bridge.set_loja_ativa(1))
    assert ok(bridge.saldo_obter())["saldo"] == "50.00"


def test_trial_bloqueia_a_partir_de_5_movimentacoes(bridge, isolated_db, monkeypatch):
    """Igual ao check_trial_limits('transacao') do legado: 5 movimentações (vendas + entradas + gastos) esgotam o trial."""
    logar_admin(bridge)
    monkeypatch.setattr(isolated_db, "is_trial_mode", lambda: True)
    hoje = datetime.date.today().isoformat()
    for _ in range(3):
        ok(bridge.saldo_adicionar_entrada("10"))
    for _ in range(2):
        ok(bridge.gasto_adicionar("1", hoje, "Material"))
    msg = "limite da versão de teste (máximo de 10 produtos e 5 movimentações)"
    fail(bridge.saldo_adicionar_entrada("10"), "INVALID_INPUT", msg)
    fail(bridge.gasto_adicionar("1", hoje, "Material"), "INVALID_INPUT", msg)
    monkeypatch.setattr(isolated_db, "is_trial_mode", lambda: False)
    ok(bridge.saldo_adicionar_entrada("10"))  # fora do trial segue liberado
