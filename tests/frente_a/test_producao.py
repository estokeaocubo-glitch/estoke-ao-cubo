# -*- coding: utf-8 -*-
"""Tela PRODUÇÃO (producao_dialog): painel, itens da ficha, produzir e loja da sessão."""
from __future__ import annotations

from tests.frente_a.conftest import criar_loja, fail, inserir_produto, linha, login_perfil, ok


def _cenario(db, loja_id=1):
    pao = inserir_produto(db, nome="Pão", qtd=0, loja_id=loja_id)
    farinha = inserir_produto(db, nome="Farinha", qtd=10, tipo_produto="insumo", unidade_medida="kg", loja_id=loja_id)
    with db._lock:
        cur = db.conn.execute("INSERT INTO fichas_tecnicas (produto_id, nome, rendimento, loja_id) VALUES (?, 'Receita Pão', 10, ?)", (pao, loja_id))
        ficha = cur.lastrowid
        db.conn.execute("INSERT INTO ficha_tecnica_itens (ficha_id, insumo_id, quantidade) VALUES (?, ?, 2)", (ficha, farinha))
        db.conn.commit()
    return pao, farinha, ficha


def test_permissoes(bridge, isolated_db):
    fail(bridge.producao_painel(), "NOT_AUTHENTICATED")
    login_perfil(bridge, isolated_db, "vendedor")
    for res in (bridge.producao_painel(), bridge.producao_ficha_itens(1), bridge.producao_registrar({})):
        fail(res, "PERMISSION_DENIED")


def test_painel_itens_e_producao(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    pao, farinha, ficha = _cenario(isolated_db)
    p = ok(bridge.producao_painel())
    assert [f["nome"] for f in p["fichas"]] == ["Receita Pão"] and p["producoes"] == []
    det = ok(bridge.producao_ficha_itens(ficha))
    assert [(i["insumo_nome"], i["quantidade"], i["unidade_medida"], i["estoque_atual"]) for i in det["itens"]] == [("Farinha", 2.0, "kg", 10.0)]
    res = ok(bridge.producao_registrar({"ficha_id": ficha, "quantidade": "20", "observacao": "lote 1", "loja_id": 99}))
    assert res["mensagem"] == "20 unidades de 'Pão' produzidas com sucesso!"
    assert linha(isolated_db, "SELECT quantidade FROM produtos WHERE id=?", (pao,))[0][0] == 20
    assert linha(isolated_db, "SELECT quantidade FROM produtos WHERE id=?", (farinha,))[0][0] == 6  # 2 por 10 un -> 4 para 20
    assert linha(isolated_db, "SELECT loja_id FROM producao_diaria")[0][0] == 1
    prod = ok(bridge.producao_painel())["producoes"]
    assert len(prod) == 1 and prod[0]["produto_nome"] == "Pão" and prod[0]["ficha_nome"] == "Receita Pão"
    assert prod[0]["quantidade_produzida"] == 20 and prod[0]["observacao"] == "lote 1"


def test_validacoes(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    _, farinha, ficha = _cenario(isolated_db)
    fail(bridge.producao_registrar("x"), "INVALID_INPUT")
    fail(bridge.producao_registrar({"ficha_id": None, "quantidade": "1"}), "INVALID_INPUT", "Selecione uma ficha técnica.")
    fail(bridge.producao_registrar({"ficha_id": ficha, "quantidade": ""}), "INVALID_INPUT", "Quantidade inválida.")
    fail(bridge.producao_registrar({"ficha_id": ficha, "quantidade": "0"}), "INVALID_INPUT", "Quantidade inválida.")
    fail(bridge.producao_registrar({"ficha_id": ficha, "quantidade": "1,5"}), "INVALID_INPUT", "Quantidade inválida.")
    fail(bridge.producao_registrar({"ficha_id": 9999, "quantidade": "1"}), "INVALID_INPUT", "Ficha técnica não encontrada.")
    fail(bridge.producao_registrar({"ficha_id": ficha, "quantidade": "100"}), "INVALID_INPUT", "Insumo 'Farinha' insuficiente. Precisa: 20.00, Tem: 10")
    assert linha(isolated_db, "SELECT quantidade FROM produtos WHERE id=?", (farinha,))[0][0] == 10
    assert linha(isolated_db, "SELECT COUNT(*) FROM producao_diaria")[0][0] == 0


def test_loja_da_sessao(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    _, _, alheia = _cenario(isolated_db, loja_id=criar_loja(isolated_db))
    assert ok(bridge.producao_painel())["fichas"] == []
    fail(bridge.producao_ficha_itens(alheia), "INVALID_INPUT", "Ficha técnica não encontrada.")
    fail(bridge.producao_registrar({"ficha_id": alheia, "quantidade": "1"}), "INVALID_INPUT", "Ficha técnica não encontrada.")
