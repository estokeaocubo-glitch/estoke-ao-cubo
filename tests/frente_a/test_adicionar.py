# -*- coding: utf-8 -*-
"""Tela ADICIONAR (t:adicionar): cadastro de produto, reposição de estoque, calculadora e permissões."""
from __future__ import annotations

from tests.frente_a.conftest import criar_loja, fail, inserir_produto, linha, login_perfil, ok

BASE = {"nome": "Camiseta", "quantidade": "10", "categoria": "Outro", "preco_venda": "49,90", "preco_compra": "20.00"}


def test_sem_login_e_sem_chave(bridge, isolated_db):
    fail(bridge.produto_criar(BASE), "NOT_AUTHENTICATED")
    fail(bridge.produto_buscar({}), "NOT_AUTHENTICATED")
    login_perfil(bridge, isolated_db, "caixa")
    for chamada in (
        lambda: bridge.produto_criar(BASE),
        lambda: bridge.produto_buscar({}),
        lambda: bridge.produto_adicionar_estoque(1, "1"),
        lambda: bridge.produto_opcoes_cadastro(),
        lambda: bridge.produto_calcular_margem("1", "2"),
    ):
        fail(chamada(), "PERMISSION_DENIED")


def test_vendedor_tem_chave_adicionar(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "vendedor")
    ok(bridge.produto_criar(BASE))
    fail(bridge.produto_listar({}), "PERMISSION_DENIED")  # LISTA exige "editar"


def test_criar_validacoes(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "admin")
    fail(bridge.produto_criar({**BASE, "nome": "  "}), "INVALID_INPUT", "Nome é obrigatório")
    fail(bridge.produto_criar({**BASE, "quantidade": "abc"}), "INVALID_INPUT", "Verifique os campos numéricos.")
    fail(bridge.produto_criar({**BASE, "quantidade": "-1"}), "INVALID_INPUT", "Verifique os campos numéricos.")
    fail(bridge.produto_criar({**BASE, "preco_venda": 49.9}), "INVALID_INPUT", "Verifique os campos numéricos.")
    fail(bridge.produto_criar({**BASE, "categoria": ""}), "INVALID_INPUT", "Categoria")
    fail(bridge.produto_criar("nao-e-dict"), "INVALID_INPUT")
    assert linha(isolated_db, "SELECT COUNT(*) FROM produtos")[0][0] == 0


def test_criar_grava_na_loja_da_sessao_e_ignora_loja_do_payload(bridge, isolated_db):
    loja2 = criar_loja(isolated_db)
    login_perfil(bridge, isolated_db, "gerente", loja_id=1)
    res = ok(bridge.produto_criar({**BASE, "loja_id": loja2, "codigo_barras": "789", "estoque_minimo": "3",
                                   "subcategoria": "Malha", "tamanho": "M", "unidade_medida": "un"}))
    assert res["mensagem"] == "Produto cadastrado com sucesso!"
    r = linha(isolated_db, "SELECT loja_id, preco, preco_compra, quantidade, estoque_minimo, subcategoria, codigo_barras FROM produtos WHERE id=?", (res["id"],))[0]
    assert tuple(r) == (1, 49.9, 20.0, 10, 3, "Malha", "789")


def test_variacoes_e_estoque_por_tamanho(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "admin")
    res = ok(bridge.produto_criar({**BASE, "estoque_p": "1", "estoque_g": "2", "variacoes": [
        {"tipo": "sapato", "tamanho": "38", "quantidade": "4"}, {"tipo": "calca", "tamanho": "42", "quantidade": "0"},
        {"tipo": "calca", "tamanho": "44", "quantidade": "2"}]}))
    assert res["variacoes"] == 2
    nomes = [r[0] for r in linha(isolated_db, "SELECT nome FROM produtos ORDER BY id")]
    assert nomes == ["Camiseta", "Camiseta - Nº 38", "Camiseta - Tam 44"]
    assert tuple(linha(isolated_db, "SELECT estoque_p, estoque_m, estoque_g FROM produtos WHERE id=?", (res["id"],))[0]) == (1, 0, 2)


def test_trial_bloqueia_apos_10_produtos(bridge, isolated_db, monkeypatch):
    login_perfil(bridge, isolated_db, "admin")
    monkeypatch.setattr(isolated_db, "is_trial_mode", lambda: True)
    for i in range(10):
        inserir_produto(isolated_db, nome=f"P{i}")
    fail(bridge.produto_criar(BASE), "INVALID_INPUT", "trial")


def test_imagem_so_por_identificador(bridge, isolated_db, tmp_path):
    login_perfil(bridge, isolated_db, "admin")
    fail(bridge.produto_criar(BASE, str(tmp_path / "foto.png")), "PERMISSION_DENIED")
    foto = tmp_path / "foto.png"
    foto.write_bytes(b"\x89PNG\r\n")
    ident = bridge._arquivos()._emitir(str(foto), "arquivo")["id"]
    res = ok(bridge.produto_criar(BASE, ident))
    img = linha(isolated_db, "SELECT imagem FROM produtos WHERE id=?", (res["id"],))[0][0]
    assert img.startswith("prod_Camiseta_") and img.endswith(".png")
    assert (tmp_path / "product_images" / img).exists()


def test_adicionar_estoque(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "vendedor")
    pid = inserir_produto(isolated_db, nome="Caneta", qtd=5)
    outra = criar_loja(isolated_db)
    alheio = inserir_produto(isolated_db, nome="Alheio", loja_id=outra)
    fail(bridge.produto_adicionar_estoque(None, "2"), "INVALID_INPUT", "Selecione um produto")
    fail(bridge.produto_adicionar_estoque(pid, "0"), "INVALID_INPUT", "quantidade válida")
    fail(bridge.produto_adicionar_estoque(pid, "x"), "INVALID_INPUT", "quantidade válida")
    fail(bridge.produto_adicionar_estoque(alheio, "2"), "INVALID_INPUT", "Produto não encontrado")
    res = ok(bridge.produto_adicionar_estoque(pid, "7"))
    assert res["quantidade"] == 12 and "+7" in res["mensagem"] and "Caneta" in res["mensagem"]
    assert linha(isolated_db, "SELECT quantidade FROM produtos WHERE id=?", (pid,))[0][0] == 12


def test_buscar_filtra_por_loja_categoria_e_busca(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "vendedor")
    inserir_produto(isolated_db, nome="Arroz", categoria="Material", codigo_barras="111")
    inserir_produto(isolated_db, nome="Feijão", categoria="Outro")
    inserir_produto(isolated_db, nome="Compartilhado", loja_id=None)
    inserir_produto(isolated_db, nome="Alheio", loja_id=criar_loja(isolated_db))
    todos = ok(bridge.produto_buscar({}))
    assert [i["nome"] for i in todos["itens"]] == ["Arroz", "Compartilhado", "Feijão"] and todos["total"] == 3
    assert [i["nome"] for i in ok(bridge.produto_buscar({"categoria": "Material"}))["itens"]] == ["Arroz"]
    assert [i["nome"] for i in ok(bridge.produto_buscar({"busca": "111"}))["itens"]] == ["Arroz"]
    assert ok(bridge.produto_buscar({"categoria": "Todas", "busca": "zzz"}))["itens"] == []
    assert isinstance(todos["itens"][0]["preco"], str)


def test_calculadora_margem_e_preco(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "admin")
    assert ok(bridge.produto_calcular_margem("0", "0"))["texto"] == ""
    assert ok(bridge.produto_calcular_margem("", "10,00"))["texto"] == "Lucro unitário: R$ 10.00 (sem custo informado)"
    r = ok(bridge.produto_calcular_margem("5", "10", "3"))
    assert r["texto"] == "Lucro unit: R$ 5.00 (50.0%)  |  Markup: 100.0%  |  Total estoque: R$ 15.00"
    fail(bridge.produto_calcular_margem(5.0, "10"), "INVALID_INPUT")
    s = ok(bridge.produto_sugerir_preco({"custo_material": "10", "horas_trabalho": "2", "valor_hora": "20", "margem_pct": "30", "risco_pct": "10"}))
    assert float(s["preco_sugerido"]) > 0
    fail(bridge.produto_sugerir_preco({"custo_material": "abc"}), "INVALID_INPUT", "campos numéricos")


def test_mensagens_do_legado_ao_adicionar_estoque(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "vendedor")
    pid = inserir_produto(isolated_db, nome="Caneta", qtd=5)
    fail(bridge.produto_adicionar_estoque(pid, "0"), "INVALID_INPUT", "Informe uma quantidade válida.")
    fail(bridge.produto_adicionar_estoque(pid, "x"), "INVALID_INPUT", "Informe uma quantidade válida.")
    res = ok(bridge.produto_adicionar_estoque(pid, "7"))
    assert res["mensagem"] == "+7 unidades adicionadas a 'Caneta'!\nNovo estoque: 12"


def test_calculadora_com_markup_e_margem_padrao_20(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "admin")
    r = ok(bridge.produto_calcular_margem("5", "10", "3"))
    assert r["texto"] == "Lucro unit: R$ 5.00 (50.0%)  |  Markup: 100.0%  |  Total estoque: R$ 15.00"
    sem_margem = ok(bridge.produto_sugerir_preco({"custo_material": "80", "horas_trabalho": "0", "valor_hora": "0", "risco_pct": "0"}))
    com_20 = ok(bridge.produto_sugerir_preco({"custo_material": "80", "horas_trabalho": "0", "valor_hora": "0", "margem_pct": "20", "risco_pct": "0"}))
    com_30 = ok(bridge.produto_sugerir_preco({"custo_material": "80", "horas_trabalho": "0", "valor_hora": "0", "margem_pct": "30", "risco_pct": "0"}))
    assert sem_margem["preco_sugerido"] == com_20["preco_sugerido"] != com_30["preco_sugerido"]  # margem vazia = 20%
    assert com_20["custo_base"] == "80.00" and "Base: 80.00" in com_20["detalhes"]  # detalhes do "Cálculo Realizado"


def test_unidades_por_nicho_como_no_legado(bridge, isolated_db, monkeypatch):
    login_perfil(bridge, isolated_db, "admin")
    esperado = {
        "padaria_acougue": ["un", "kg", "g", "L", "mL"],
        "casa_construcao": ["un", "m", "kg", "g", "L", "mL", "barra", "rolo", "pacote", "saco"],
        "pet_shop_agro": ["un", "kg", "g", "saco (15kg)", "saco (20kg)", "frasco", "dose", "pacote"],
        "farmacia_suplementos": ["un", "cx", "frasco", "blister", "pote", "g", "kg", "dose"],
    }
    for nicho, unidades in esperado.items():
        monkeypatch.setattr(bridge._config, "get_business_type", lambda n=nicho: n)
        assert ok(bridge.produto_opcoes_cadastro())["unidades"] == unidades


def test_opcoes_cadastro_por_nicho(bridge, isolated_db, monkeypatch):
    login_perfil(bridge, isolated_db, "admin")
    monkeypatch.setattr(bridge._config, "get_business_type", lambda: "loja_roupa")
    o = ok(bridge.produto_opcoes_cadastro())
    assert "tamanhos_pmgg" in o["campos_extras"] and "Outro" in o["categorias"] and o["estoque_minimo_padrao"] == 5
    assert ok(bridge.produto_subcategorias("Outro")) == {"subcategorias": []}
