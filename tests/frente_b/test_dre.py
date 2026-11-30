# -*- coding: utf-8 -*-
"""DRE, fluxo de caixa e comissões (dre_*): valores, validações, permissão e loja da sessão."""
from __future__ import annotations

import datetime

from tests.frente_b.util import fail, logar_admin, logar_perfil, ok

HOJE = datetime.date.today().isoformat()


def _vender(db, valor, lucro, loja_id=1, vendedor="Ana", tx="tx1"):
    db.conn.execute(
        "INSERT INTO vendas (produto_id, quantidade, valor_total, data_venda, lucro, forma_pagamento, cliente, status, "
        "desconto, loja_id, vendedor, transacao_id) VALUES (NULL, 1, ?, ?, ?, 'Dinheiro', 'X', 'Concluída', 0, ?, ?, ?)",
        (valor, HOJE + "T10:00:00", lucro, loja_id, vendedor, tx),
    )
    db.conn.commit()


def test_sem_login_e_sem_permissao(bridge, isolated_db):
    for chamada in (bridge.dre_obter, bridge.dre_fluxo_caixa, bridge.dre_comissoes):
        fail(chamada(), "NOT_AUTHENTICATED")
    logar_perfil(bridge, isolated_db, "vend_dre", "vendedor")
    for chamada in (bridge.dre_obter, bridge.dre_fluxo_caixa, bridge.dre_comissoes):
        fail(chamada(), "PERMISSION_DENIED")


def test_dre_calcula_e_formata_dinheiro_como_texto(bridge, isolated_db):
    _vender(isolated_db, 200.0, 80.0)
    isolated_db.adicionar_gasto(HOJE, 30.0, "Aluguel", "x", tipo="Fixo", loja_id=1)
    isolated_db.adicionar_gasto(HOJE, 10.0, "Material", "y", tipo="Variável", loja_id=1)
    logar_admin(bridge)
    for periodo in ("mes", "trimestre", "ano"):
        dre = ok(bridge.dre_obter(periodo))
        assert dre["periodo"] == periodo and dre["receita_bruta"] == "200.00"
        assert dre["cmv"] == "120.00" and dre["lucro_bruto"] == "80.00"
        assert dre["despesas_fixas"] == "30.00" and dre["despesas_variaveis"] == "10.00"
        assert dre["resultado_liquido"] == "40.00" and dre["margem_bruta"] == "40.00" and dre["margem_liquida"] == "20.00"
        assert all(isinstance(v, str) for v in dre.values())
    assert ok(bridge.dre_obter())["periodo"] == "mes"
    fail(bridge.dre_obter("semana"), "INVALID_INPUT", "Período inválido")


def test_dre_isolada_por_loja_da_sessao(bridge, isolated_db):
    loja2 = isolated_db.adicionar_loja("Filial DRE")
    _vender(isolated_db, 100.0, 50.0, loja_id=1, tx="a")
    _vender(isolated_db, 999.0, 10.0, loja_id=loja2, tx="b")
    logar_admin(bridge)
    assert ok(bridge.dre_obter(loja_id=loja2))["receita_bruta"] == "100.00"  # loja_id do JS é descartado
    ok(bridge.set_loja_ativa(loja2))
    assert ok(bridge.dre_obter())["receita_bruta"] == "999.00"


def test_fluxo_de_caixa(bridge, isolated_db):
    _vender(isolated_db, 300.0, 100.0)
    isolated_db.adicionar_entrada(500.0, "Aporte", loja_id=1)
    futuro = (datetime.date.today() + datetime.timedelta(days=5)).isoformat()
    isolated_db.adicionar_conta_pagar("Boleto", 120.0, futuro, loja_id=1)
    logar_admin(bridge)
    fluxo = ok(bridge.dre_fluxo_caixa("30"))
    assert fluxo["dias"] == 30 and fluxo["saldo_atual"] == "500.00"
    assert fluxo["media_diaria_vendas"] == "10.00"
    tipos = {i["tipo"] for i in fluxo["projecao"]}
    assert "projecao_vendas" in tipos and "saida" in tipos
    assert all(isinstance(i["valor"], str) and i["tipo_rotulo"] for i in fluxo["projecao"])
    assert ok(bridge.dre_fluxo_caixa())["dias"] == 90
    for ruim in (0, 45, "abc", 30.5, True):
        fail(bridge.dre_fluxo_caixa(ruim), "INVALID_INPUT", "Horizonte inválido")


def test_comissoes(bridge, isolated_db):
    isolated_db.adicionar_vendedor("Ana", comissao=10, loja_id=1)
    _vender(isolated_db, 200.0, 80.0, vendedor="Ana", tx="c1")
    _vender(isolated_db, 50.0, 20.0, vendedor="Fantasma", tx="c2")
    logar_admin(bridge)
    for periodo in ("semana", "mes", "ano"):
        res = ok(bridge.dre_comissoes(periodo))
        assert res["periodo"] == periodo
    res = ok(bridge.dre_comissoes("mes"))
    nomes = {v["vendedor"]: v for v in res["vendas"]}
    assert nomes["Ana"]["comissao"] == "20.00" and nomes["Ana"]["taxa_comissao"] == "10"
    assert nomes["Fantasma (vendedor removido)"]["comissao"] == "0.00"
    assert res["total_vendas"] == "20.00" and res["total"] == "20.00" and res["total_servicos"] == "0.00"
    fail(bridge.dre_comissoes("trimestre"), "INVALID_INPUT", "Período inválido")


def test_taxa_de_comissao_sem_arredondar(bridge, isolated_db):
    isolated_db.adicionar_vendedor("Bia", comissao=12.345, loja_id=1)
    _vender(isolated_db, 100.0, 40.0, vendedor="Bia", tx="c9")
    logar_admin(bridge)
    nomes = {v["vendedor"]: v for v in ok(bridge.dre_comissoes("mes"))["vendas"]}
    assert nomes["Bia"]["taxa_comissao"] == "12.345"
