# -*- coding: utf-8 -*-
"""Tela KITS (kit_manager): composição, validações do legado, disponibilidade e loja da sessão."""
from __future__ import annotations

from tests.frente_a.conftest import criar_loja, fail, inserir_produto, linha, login_perfil, ok


def test_permissoes(bridge, isolated_db):
    fail(bridge.kit_listar(), "NOT_AUTHENTICATED")
    login_perfil(bridge, isolated_db, "caixa")
    fail(bridge.kit_listar(), "PERMISSION_DENIED")
    fail(bridge.kit_salvar({}), "PERMISSION_DENIED")


def test_salvar_validacoes(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "vendedor")  # vendedor tem a chave kits
    inserir_produto(isolated_db, nome="Caneta")
    inserir_produto(isolated_db, nome="Alheio", loja_id=criar_loja(isolated_db))
    item = [{"nome": "Caneta", "quantidade": "2"}]
    fail(bridge.kit_salvar("x"), "INVALID_INPUT")
    fail(bridge.kit_salvar({"nome": " ", "preco_venda": "10", "itens": item}), "INVALID_INPUT", "Defina um nome para o kit.")
    fail(bridge.kit_salvar({"nome": "K", "preco_venda": "10", "itens": []}), "INVALID_INPUT", "pelo menos um produto")
    fail(bridge.kit_salvar({"nome": "K", "preco_venda": "abc", "itens": item}), "INVALID_INPUT", "Preço inválido")
    fail(bridge.kit_salvar({"nome": "K", "preco_venda": "10", "itens": [{"nome": "Caneta", "quantidade": "0"}]}), "INVALID_INPUT", "Quantidade inválida.")
    fail(bridge.kit_salvar({"nome": "K", "preco_venda": "10", "itens": [{"nome": "Alheio", "quantidade": "1"}]}), "INVALID_INPUT", "não encontrado")
    assert linha(isolated_db, "SELECT COUNT(*) FROM kits")[0][0] == 0


def test_salvar_e_listar_com_disponibilidade(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    inserir_produto(isolated_db, nome="Caneta", qtd=9)
    inserir_produto(isolated_db, nome="Caderno", qtd=3)
    res = ok(bridge.kit_salvar({"nome": "Kit Escolar", "preco_venda": "25,90", "loja_id": 99, "itens": [
        {"nome": "Caneta", "quantidade": "2"}, {"nome": "Caderno", "quantidade": "1"}]}))
    assert res["mensagem"] == "Kit criado com sucesso!\nEle aparecerá no PDV."
    assert linha(isolated_db, "SELECT loja_id, preco_venda FROM kits WHERE id=?", (res["id"],))[0][:] == (1, 25.9)
    kits = ok(bridge.kit_listar())["kits"]
    assert len(kits) == 1 and kits[0]["preco_venda"] == "25.90" and kits[0]["disponivel"] == 3
    assert kits[0]["componentes"] == [{"nome": "Caneta", "quantidade": 2}, {"nome": "Caderno", "quantidade": 1}]


def test_listar_isola_por_loja(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    outra = criar_loja(isolated_db)
    with isolated_db._lock:
        isolated_db.conn.execute("INSERT INTO kits (nome, quantidade, preco_venda, preco_compra, loja_id) VALUES ('Alheio',0,1,0,?)", (outra,))
        isolated_db.conn.commit()
    assert ok(bridge.kit_listar())["kits"] == []
