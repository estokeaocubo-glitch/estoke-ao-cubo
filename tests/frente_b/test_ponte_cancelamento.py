# -*- coding: utf-8 -*-
"""Ponte aba Vendas -> PDV: venda gravada aparece no relatório e o cancelamento a devolve como "Cancelada"."""
from __future__ import annotations

from tests.frente_b.util import ADMIN_LOGIN, ADMIN_SENHA, fail, logar_admin, logar_perfil, ok


def _vender_pelo_pdv(bridge, db):
    db.abrir_caixa(100.0, "Caixa ponte", usuario_id=1, loja_id=1)
    db.adicionar_produto("Café Ponte", 20, 25.00, categoria="Bebidas", codigo_barras="7890099", preco_compra=12.00)
    pid = int(db.listar_produtos().iloc[0]["id"])
    chk = ok(bridge.pdv_iniciar_checkout())["checkout_id"]
    item = {"id": pid, "type": "produto", "nome": "Café Ponte", "qtd": "1", "preco": "25.00", "preco_original": "25.00", "preco_compra": "12.00"}
    return ok(bridge.pdv_finalizar_venda({"checkout_id": chk, "itens": [item], "pagamentos": [{"forma": "Dinheiro", "valor": "25.00"}]}))["transacao_id"]


def test_cancelar_pela_aba_vendas_volta_como_cancelada(bridge, isolated_db):
    logar_admin(bridge)
    tx = _vender_pelo_pdv(bridge, isolated_db)
    antes = ok(bridge.relatorio_vendas("hoje"))
    linha = next(i for i in antes["itens"] if i["transacao_id"] == tx)
    assert linha["status"] == "Concluída" and linha["cancelavel"] is True
    assert antes["total_valor"] == "25.00" and antes["qtd_vendas"] == 1

    # Perfil sem isenção: sem grant de supervisor o cancelamento é recusado e a venda segue concluída.
    ok(bridge.logout())
    logar_perfil(bridge, isolated_db, "vend_ponte", "vendedor")
    fail(bridge.pdv_cancelar_venda(tx, "Cliente desistiu"), "PERMISSION_DENIED")
    grant = ok(bridge.autorizar_supervisor(ADMIN_LOGIN, ADMIN_SENHA, "cancelar_venda", {"transacao_id": tx}))["grant_id"]
    assert ok(bridge.pdv_cancelar_venda(tx, "Cliente desistiu", grant))["transacao_id"] == tx

    ok(bridge.logout())
    logar_admin(bridge)
    depois = ok(bridge.relatorio_vendas("hoje"))
    linha = next(i for i in depois["itens"] if i["transacao_id"] == tx)
    assert linha["status"] == "Cancelada" and linha["cancelavel"] is False  # segue listada, sem botão de cancelar
    assert depois["total_valor"] == "0.00" and depois["qtd_vendas"] == 0  # KPIs/totais sem canceladas
