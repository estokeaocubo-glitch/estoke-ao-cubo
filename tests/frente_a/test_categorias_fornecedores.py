# -*- coding: utf-8 -*-
"""Telas CATEGORIAS e FORNECEDORES (categorias_manager / fornecedores_manager)."""
from __future__ import annotations

from tests.frente_a.conftest import fail, linha, login_perfil, ok


def _cat(nome, tipo="produto", nivel="categoria", categoria="", sub="" ):
    return {"tipo": tipo, "nivel": nivel, "categoria": categoria, "subcategoria": sub, "nome": nome}


def test_permissoes(bridge, isolated_db):
    fail(bridge.categoria_arvore("produto"), "NOT_AUTHENTICATED")
    fail(bridge.fornecedor_listar(), "NOT_AUTHENTICATED")
    login_perfil(bridge, isolated_db, "vendedor")  # vendedor não tem categorias nem fornecedores
    for res in (bridge.categoria_arvore("produto"), bridge.categoria_salvar({}), bridge.categoria_remover({}),
                bridge.fornecedor_listar(), bridge.fornecedor_adicionar({}), bridge.fornecedor_remover(1)):
        fail(res, "PERMISSION_DENIED")


def test_arvore_completa_e_tipos_independentes(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    ok(bridge.categoria_salvar(_cat("Camisa Teste")))
    ok(bridge.categoria_salvar(_cat("Malha", nivel="subcategoria", categoria="Camisa Teste")))
    ok(bridge.categoria_salvar(_cat("Lisa", nivel="sub_subcategoria", categoria="Camisa Teste", sub="Malha")))
    ok(bridge.categoria_salvar(_cat("gg", nivel="tamanho", categoria="Camisa Teste", sub="Malha")))
    ok(bridge.categoria_salvar(_cat("Aluguel Teste", tipo="gasto")))
    arvore = ok(bridge.categoria_arvore("produto"))
    cat = next(c for c in arvore["categorias"] if c["nome"] == "Camisa Teste")
    assert cat["subcategorias"] == [{"nome": "Malha", "sub_subcategorias": ["Lisa"], "tamanhos": ["GG"]}]
    assert "Aluguel Teste" not in [c["nome"] for c in arvore["categorias"]]
    assert "Aluguel Teste" in [c["nome"] for c in ok(bridge.categoria_arvore("gasto"))["categorias"]]


def test_validacoes_e_mensagens_do_legado(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    assert ok(bridge.categoria_salvar(_cat("  Brinde  ")))["mensagem"] == "Categoria 'Brinde' adicionada!"
    fail(bridge.categoria_salvar(_cat("Brinde")), "INVALID_INPUT", "Categoria 'Brinde' já existe.")
    fail(bridge.categoria_salvar(_cat("  ")), "INVALID_INPUT", "Digite um nome para a categoria.")
    fail(bridge.categoria_salvar("x"), "INVALID_INPUT")
    fail(bridge.categoria_salvar(_cat("X", tipo="outro")), "INVALID_INPUT", "Tipo de categoria inválido.")
    fail(bridge.categoria_salvar(_cat("X", nivel="avo", categoria="Brinde")), "INVALID_INPUT", "Nível de categoria inválido.")
    fail(bridge.categoria_salvar(_cat("S", nivel="subcategoria", categoria="Inexistente")), "INVALID_INPUT", "Categoria não encontrada.")
    ok(bridge.categoria_salvar(_cat("Sub", nivel="subcategoria", categoria="Brinde")))
    fail(bridge.categoria_salvar(_cat("Sub", nivel="subcategoria", categoria="Brinde")), "INVALID_INPUT", "Subcategoria já existe.")
    fail(bridge.categoria_salvar(_cat(" ", nivel="subcategoria", categoria="Brinde")), "INVALID_INPUT", "Informe o nome da subcategoria.")
    ok(bridge.categoria_salvar(_cat("SS", nivel="sub_subcategoria", categoria="Brinde", sub="Sub")))
    fail(bridge.categoria_salvar(_cat("SS", nivel="sub_subcategoria", categoria="Brinde", sub="Sub")), "INVALID_INPUT", "Sub-subcategoria já existe.")
    fail(bridge.categoria_salvar(_cat("", nivel="sub_subcategoria", categoria="Brinde", sub="Sub")), "INVALID_INPUT", "Informe a sub-subcategoria.")
    fail(bridge.categoria_salvar(_cat("", nivel="tamanho", categoria="Brinde", sub="Sub")), "INVALID_INPUT", "Informe o tamanho.")
    fail(bridge.categoria_salvar(_cat("P", nivel="tamanho", categoria="Brinde", sub="Nada")), "INVALID_INPUT", "Subcategoria não encontrada.")
    ok(bridge.categoria_salvar(_cat("p", nivel="tamanho", categoria="Brinde", sub="Sub")))
    ok(bridge.categoria_salvar(_cat("P", nivel="tamanho", categoria="Brinde", sub="Sub")))  # duplicado é ignorado
    cat = next(c for c in ok(bridge.categoria_arvore("produto"))["categorias"] if c["nome"] == "Brinde")
    assert cat["subcategorias"][0]["tamanhos"] == ["P"]


def test_remover_em_cascata_e_por_nivel(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "admin")
    ok(bridge.categoria_salvar(_cat("Remove")))
    ok(bridge.categoria_salvar(_cat("Sub", nivel="subcategoria", categoria="Remove")))
    ok(bridge.categoria_salvar(_cat("SS", nivel="sub_subcategoria", categoria="Remove", sub="Sub")))
    ok(bridge.categoria_salvar(_cat("M", nivel="tamanho", categoria="Remove", sub="Sub")))
    ok(bridge.categoria_remover(_cat("SS", nivel="sub_subcategoria", categoria="Remove", sub="Sub")))
    ok(bridge.categoria_remover(_cat("M", nivel="tamanho", categoria="Remove", sub="Sub")))
    fail(bridge.categoria_remover(_cat("Nada", nivel="subcategoria", categoria="Remove")), "INVALID_INPUT", "Subcategoria não encontrada.")
    ok(bridge.categoria_remover(_cat("Sub", nivel="subcategoria", categoria="Remove")))
    ok(bridge.categoria_salvar(_cat("Sub2", nivel="subcategoria", categoria="Remove")))
    assert ok(bridge.categoria_remover(_cat("Remove")))["mensagem"] == "Item removido!"
    assert "Remove" not in [c["nome"] for c in ok(bridge.categoria_arvore("produto"))["categorias"]]
    fail(bridge.categoria_remover(_cat("Remove")), "INVALID_INPUT", "Categoria não encontrada.")


def test_fornecedores_crud_e_validacoes(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    assert ok(bridge.fornecedor_listar())["fornecedores"] == []
    fail(bridge.fornecedor_adicionar("x"), "INVALID_INPUT")
    fail(bridge.fornecedor_adicionar({"nome": "A", "contato": "", "produto_fornecido": "Tecido"}), "INVALID_INPUT", "Preencha todos os campos.")
    assert ok(bridge.fornecedor_adicionar({"nome": " Têxtil Sul ", "contato": "11 9999-0000", "produto_fornecido": "Malha"}))["mensagem"] == "Item adicionado!"
    lista = ok(bridge.fornecedor_listar())["fornecedores"]
    assert [(f["nome"], f["contato"], f["produto_fornecido"]) for f in lista] == [("Têxtil Sul", "11 9999-0000", "Malha")]
    fail(bridge.fornecedor_remover(9999), "INVALID_INPUT", "Fornecedor não encontrado.")
    fail(bridge.fornecedor_remover("abc"), "INVALID_INPUT", "Selecione um fornecedor.")
    assert ok(bridge.fornecedor_remover(lista[0]["id"]))["mensagem"] == "Item removido!"
    assert linha(isolated_db, "SELECT COUNT(*) FROM fornecedores")[0][0] == 0
