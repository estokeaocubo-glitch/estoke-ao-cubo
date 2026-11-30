# -*- coding: utf-8 -*-
"""Tela INSUMOS (insumos_manager): estoque, baixas, fichas técnicas, permissões e loja da sessão."""
from __future__ import annotations

from tests.frente_a.conftest import criar_loja, fail, inserir_produto, linha, login_perfil, ok


def _insumo(db, nome="Farinha", qtd=10, **extra):
    return inserir_produto(db, nome=nome, qtd=qtd, tipo_produto="insumo", unidade_medida="kg", **extra)


def test_permissoes(bridge, isolated_db):
    fail(bridge.insumo_painel(), "NOT_AUTHENTICATED")
    login_perfil(bridge, isolated_db, "vendedor")
    for res in (bridge.insumo_painel(), bridge.insumo_baixar({}), bridge.insumo_ficha_itens(1),
                bridge.insumo_ficha_criar({}), bridge.insumo_ficha_remover(1)):
        fail(res, "PERMISSION_DENIED")


def test_painel_estoque_com_alerta_e_loja(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    _insumo(isolated_db, "Farinha", 3)  # <= mínimo padrão 5? o inserir usa estoque_minimo do banco
    _insumo(isolated_db, "Açúcar", 50, estoque_minimo=5)
    _insumo(isolated_db, "Alheio", 1, loja_id=criar_loja(isolated_db))
    inserir_produto(isolated_db, nome="Pão")  # produto vendável não aparece em insumos
    p = ok(bridge.insumo_painel())
    assert [i["nome"] for i in p["insumos"]] == ["Açúcar", "Farinha"]
    por_nome = {i["nome"]: i for i in p["insumos"]}
    assert por_nome["Farinha"]["baixo"] is True and por_nome["Açúcar"]["baixo"] is False
    assert por_nome["Farinha"]["unidade_medida"] == "kg"
    assert [x["nome"] for x in p["produtos_finais"]] == ["Pão"]
    assert p["baixas"] == [] and p["fichas"] == []


def test_baixa_validacoes_e_efeito(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    i = _insumo(isolated_db, "Farinha", 10)
    alheio = _insumo(isolated_db, "Alheio", 10, loja_id=criar_loja(isolated_db))
    fail(bridge.insumo_baixar("x"), "INVALID_INPUT")
    fail(bridge.insumo_baixar({"insumo_id": None, "quantidade": "1"}), "INVALID_INPUT", "Selecione um insumo.")
    fail(bridge.insumo_baixar({"insumo_id": i, "quantidade": ""}), "INVALID_INPUT", "Quantidade inválida.")
    fail(bridge.insumo_baixar({"insumo_id": i, "quantidade": "-1"}), "INVALID_INPUT", "Quantidade inválida.")
    fail(bridge.insumo_baixar({"insumo_id": i, "quantidade": "11"}), "INVALID_INPUT", "Estoque insuficiente. Disponível: 10")
    fail(bridge.insumo_baixar({"insumo_id": alheio, "quantidade": "1"}), "INVALID_INPUT", "Insumo não encontrado.")
    res = ok(bridge.insumo_baixar({"insumo_id": i, "quantidade": "2,5", "motivo": ""}))
    assert res["mensagem"] == "Baixa de 2.5 de 'Farinha' registrada."
    assert linha(isolated_db, "SELECT quantidade FROM produtos WHERE id=?", (i,))[0][0] == 7.5
    assert linha(isolated_db, "SELECT motivo, loja_id FROM baixa_insumos")[0][:] == ("Uso diário", 1)
    baixas = ok(bridge.insumo_painel())["baixas"]
    assert len(baixas) == 1 and baixas[0]["insumo_nome"] == "Farinha" and baixas[0]["quantidade"] == 2.5


def test_ficha_criar_listar_itens_e_remover(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    pao = inserir_produto(isolated_db, nome="Pão", qtd=0)
    farinha = _insumo(isolated_db, "Farinha", 10)
    alheio = _insumo(isolated_db, "Alheio", 10, loja_id=criar_loja(isolated_db))
    itens = [{"insumo_id": farinha, "quantidade": "2"}]
    fail(bridge.insumo_ficha_criar("x"), "INVALID_INPUT")
    fail(bridge.insumo_ficha_criar({"produto_id": None, "nome": "R", "rendimento": "1", "itens": itens}), "INVALID_INPUT", "Selecione o produto final.")
    fail(bridge.insumo_ficha_criar({"produto_id": pao, "nome": " ", "rendimento": "1", "itens": itens}), "INVALID_INPUT", "Nome da ficha é obrigatório.")
    fail(bridge.insumo_ficha_criar({"produto_id": pao, "nome": "R", "rendimento": "0", "itens": itens}), "INVALID_INPUT", "Rendimento deve ser um número inteiro positivo.")
    fail(bridge.insumo_ficha_criar({"produto_id": pao, "nome": "R", "rendimento": "1", "itens": []}), "INVALID_INPUT", "Adicione ao menos um insumo à ficha.")
    fail(bridge.insumo_ficha_criar({"produto_id": pao, "nome": "R", "rendimento": "1", "itens": [{"insumo_id": None, "quantidade": "1"}]}), "INVALID_INPUT", "Adicione ao menos um insumo à ficha.")
    fail(bridge.insumo_ficha_criar({"produto_id": pao, "nome": "R", "rendimento": "1", "itens": [{"insumo_id": alheio, "quantidade": "1"}]}), "INVALID_INPUT", "Insumo não encontrado.")
    fail(bridge.insumo_ficha_criar({"produto_id": farinha, "nome": "R", "rendimento": "1", "itens": itens}), "INVALID_INPUT", "Produto não encontrado.")
    res = ok(bridge.insumo_ficha_criar({"produto_id": pao, "nome": "Receita Pão", "rendimento": "10", "itens": itens, "loja_id": 99}))
    assert res["mensagem"] == "Ficha 'Receita Pão' criada!"
    assert linha(isolated_db, "SELECT loja_id FROM fichas_tecnicas WHERE id=?", (res["id"],))[0][0] == 1
    ficha = ok(bridge.insumo_painel())["fichas"][0]
    assert (ficha["nome"], ficha["produto_nome"], ficha["rendimento"]) == ("Receita Pão", "Pão", 10)
    det = ok(bridge.insumo_ficha_itens(res["id"]))
    assert det["ficha"]["nome"] == "Receita Pão"
    assert [(x["insumo_nome"], x["quantidade"], x["unidade_medida"], x["estoque_atual"]) for x in det["itens"]] == [("Farinha", 2.0, "kg", 10.0)]
    fail(bridge.insumo_ficha_itens(9999), "INVALID_INPUT", "Ficha técnica não encontrada.")
    fail(bridge.insumo_ficha_remover(9999), "INVALID_INPUT", "Ficha técnica não encontrada.")
    ok(bridge.insumo_ficha_remover(res["id"]))
    assert ok(bridge.insumo_painel())["fichas"] == []


def test_ficha_de_outra_loja_fica_invisivel(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    outra = criar_loja(isolated_db)
    pao = inserir_produto(isolated_db, nome="Pão", loja_id=outra)
    with isolated_db._lock:
        cur = isolated_db.conn.execute("INSERT INTO fichas_tecnicas (produto_id, nome, rendimento, loja_id) VALUES (?, 'Alheia', 1, ?)", (pao, outra))
        isolated_db.conn.commit()
    assert ok(bridge.insumo_painel())["fichas"] == []
    fail(bridge.insumo_ficha_itens(cur.lastrowid), "INVALID_INPUT", "Ficha técnica não encontrada.")
    fail(bridge.insumo_ficha_remover(cur.lastrowid), "INVALID_INPUT", "Ficha técnica não encontrada.")
