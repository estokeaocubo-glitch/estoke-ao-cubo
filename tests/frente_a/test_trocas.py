# -*- coding: utf-8 -*-
"""Tela TROCAS (trocas_dialog): painel, registro, estoque, diferença financeira e loja da sessão."""
from __future__ import annotations

from tests.frente_a.conftest import criar_loja, fail, inserir_produto, linha, login_perfil, ok


def _dados(dev, **extra):
    return {"tipo": "troca", "cliente": "Consumidor Final", "produto_devolvido_id": dev, "qtd_devolvida": "1",
            "produto_novo_id": None, "qtd_nova": "1", "diferenca_valor": "0", "observacao": "", **extra}


def test_sem_login(bridge):
    fail(bridge.troca_painel(), "NOT_AUTHENTICATED")
    fail(bridge.troca_registrar({}), "NOT_AUTHENTICATED")


def test_painel_loja_clientes_e_historico(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "caixa")  # TROCAS usa a chave vender, que o caixa tem
    a = inserir_produto(isolated_db, nome="Camiseta", qtd=4)
    inserir_produto(isolated_db, nome="Alheio", loja_id=criar_loja(isolated_db))
    isolated_db.adicionar_cliente("Maria", "1199", "") if hasattr(isolated_db, "adicionar_cliente") else None
    painel = ok(bridge.troca_painel())
    assert [p["nome"] for p in painel["produtos"]] == ["Camiseta"]
    assert painel["clientes"] == ["Consumidor Final", "Maria"] and painel["trocas"] == []
    ok(bridge.troca_registrar(_dados(a)))
    assert len(ok(bridge.troca_painel())["trocas"]) == 1


def test_devolucao_repoe_estoque_e_lanca_gasto(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "vendedor")
    a = inserir_produto(isolated_db, nome="Camiseta", qtd=4)
    res = ok(bridge.troca_registrar(_dados(a, tipo="devolucao", qtd_devolvida="2", diferenca_valor="-15,50", observacao="defeito")))
    assert res["mensagem"] == "Devolução registrada com sucesso!"
    assert linha(isolated_db, "SELECT quantidade FROM produtos WHERE id=?", (a,))[0][0] == 6
    assert linha(isolated_db, "SELECT valor, categoria, loja_id FROM gastos WHERE categoria='Devolução'")[0][:] == (15.5, "Devolução", 1)
    h = ok(bridge.troca_painel())["trocas"][0]
    assert h["tipo"] == "devolucao" and h["diferenca_valor"] == "-15.50" and h["observacao"] == "defeito"


def test_troca_move_os_dois_estoques_e_ignora_loja_do_payload(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    a = inserir_produto(isolated_db, nome="Azul", qtd=1)
    b = inserir_produto(isolated_db, nome="Verde", qtd=5)
    ok(bridge.troca_registrar(_dados(a, produto_novo_id=b, qtd_nova="2", diferenca_valor="10", loja_id=99)))
    assert linha(isolated_db, "SELECT quantidade FROM produtos WHERE id=?", (a,))[0][0] == 2
    assert linha(isolated_db, "SELECT quantidade FROM produtos WHERE id=?", (b,))[0][0] == 3
    assert linha(isolated_db, "SELECT loja_id FROM trocas_devolucoes")[0][0] == 1
    assert linha(isolated_db, "SELECT valor FROM entradas WHERE descricao LIKE 'Troca%'")[0][0] == 10.0


def test_validacoes(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    a = inserir_produto(isolated_db, nome="Azul", qtd=1)
    b = inserir_produto(isolated_db, nome="Verde", qtd=1)
    alheio = inserir_produto(isolated_db, nome="Alheio", loja_id=criar_loja(isolated_db))
    fail(bridge.troca_registrar("x"), "INVALID_INPUT")
    fail(bridge.troca_registrar(_dados(None)), "INVALID_INPUT", "Selecione o produto devolvido.")
    fail(bridge.troca_registrar(_dados(a, qtd_devolvida="0")), "INVALID_INPUT", "Quantidade devolvida inválida.")
    fail(bridge.troca_registrar(_dados(a, qtd_devolvida="abc")), "INVALID_INPUT", "Quantidade devolvida inválida.")
    fail(bridge.troca_registrar(_dados(a, tipo="outro")), "INVALID_INPUT", "Tipo inválido.")
    fail(bridge.troca_registrar(_dados(alheio)), "INVALID_INPUT", "Produto não encontrado.")
    fail(bridge.troca_registrar(_dados(a, produto_novo_id=alheio)), "INVALID_INPUT", "Produto não encontrado.")
    fail(bridge.troca_registrar(_dados(a, produto_novo_id=b, qtd_nova="5")), "INVALID_INPUT", "Estoque insuficiente do produto novo. Disponível: 1")
    fail(bridge.troca_registrar(_dados(a, diferenca_valor=1.5)), "INVALID_INPUT", "texto decimal")
    assert linha(isolated_db, "SELECT COUNT(*) FROM trocas_devolucoes")[0][0] == 0
    assert linha(isolated_db, "SELECT quantidade FROM produtos WHERE id=?", (a,))[0][0] == 1
