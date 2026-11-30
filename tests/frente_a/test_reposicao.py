# -*- coding: utf-8 -*-
"""Tela REPOSIÇÃO (lista_reposicao): itens abaixo do mínimo, texto do WhatsApp e loja."""
from __future__ import annotations

from tests.frente_a.conftest import criar_loja, fail, inserir_produto, login_perfil, ok


def test_permissoes(bridge, isolated_db):
    fail(bridge.reposicao_listar(), "NOT_AUTHENTICATED")
    login_perfil(bridge, isolated_db, "caixa")
    fail(bridge.reposicao_listar(), "PERMISSION_DENIED")


def test_lista_vazia(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    inserir_produto(isolated_db, nome="Sobra", qtd=50, estoque_minimo=5)
    assert ok(bridge.reposicao_listar()) == {"itens": [], "texto": ""}


def test_itens_ordem_texto_e_isolamento(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    inserir_produto(isolated_db, nome="Zerado", qtd=0, estoque_minimo=10, categoria="Material")
    inserir_produto(isolated_db, nome="Quase", qtd=4, estoque_minimo=5)
    inserir_produto(isolated_db, nome="Insumo", qtd=0, estoque_minimo=5, tipo_produto="insumo")
    inserir_produto(isolated_db, nome="SemMinimo", qtd=0, estoque_minimo=0)
    inserir_produto(isolated_db, nome="Alheio", qtd=0, estoque_minimo=5, loja_id=criar_loja(isolated_db))
    r = ok(bridge.reposicao_listar())
    assert [i["nome"] for i in r["itens"]] == ["Zerado", "Quase"]
    assert r["itens"][0]["qtd_repor"] == 10 and r["itens"][0]["categoria"] == "Material"
    assert r["texto"].startswith("📋 *Lista de Reposição*")
    assert "• Zerado: repor 10un (atual: 0, mín: 10)" in r["texto"]
