# -*- coding: utf-8 -*-
"""Tela LISTA (t:lista): produtos (editar/remover), tarefas e isolamento por loja."""
from __future__ import annotations

from tests.frente_a.conftest import criar_loja, fail, inserir_produto, linha, login_perfil, ok


def _tarefa(db, area="Estoque", tarefa="Repor X", prioridade="Alta", status="Pendente", loja_id=1) -> int:
    with db._lock:
        cur = db.conn.execute(
            "INSERT INTO estabelecimento (area_local, tarefa, status, prioridade, loja_id) VALUES (?,?,?,?,?)",
            (area, tarefa, status, prioridade, loja_id),
        )
        db.conn.commit()
        return int(cur.lastrowid)


def test_permissoes(bridge, isolated_db):
    fail(bridge.produto_listar({}), "NOT_AUTHENTICATED")
    fail(bridge.tarefa_listar({}), "NOT_AUTHENTICATED")
    login_perfil(bridge, isolated_db, "vendedor")  # tem adicionar, mas não editar/remover
    pid = inserir_produto(isolated_db)
    fail(bridge.produto_listar({}), "PERMISSION_DENIED")
    fail(bridge.produto_atualizar(pid, {}), "PERMISSION_DENIED")
    fail(bridge.produto_remover(pid), "PERMISSION_DENIED")
    fail(bridge.tarefa_listar({}), "PERMISSION_DENIED")
    fail(bridge.tarefa_remover(1), "PERMISSION_DENIED")


def test_miniaturas_so_da_loja_e_so_da_pasta_de_imagens(bridge, isolated_db, tmp_path):
    import base64
    import io

    from PIL import Image

    pasta = tmp_path / "product_images"
    pasta.mkdir(exist_ok=True)
    Image.new("RGB", (300, 200), "red").save(pasta / "a.png")
    (pasta / "ruim.png").write_bytes(b"nao e imagem")
    Image.new("RGB", (10, 10), "blue").save(tmp_path / "fora_real.png")
    login_perfil(bridge, isolated_db, "gerente")
    a = inserir_produto(isolated_db, nome="Com foto", imagem="a.png")
    b = inserir_produto(isolated_db, nome="Foto quebrada", imagem="ruim.png")
    c = inserir_produto(isolated_db, nome="Sem foto")
    d = inserir_produto(isolated_db, nome="Traversal", imagem="../fora_real.png")
    e = inserir_produto(isolated_db, nome="Alheio", imagem="a.png", loja_id=criar_loja(isolated_db))
    r = ok(bridge.produto_miniaturas([a, b, c, d, e, "x", True]))["miniaturas"]
    assert set(r) == {str(a)} and r[str(a)].startswith("data:image/png;base64,")
    img = Image.open(io.BytesIO(base64.b64decode(r[str(a)].split(",", 1)[1])))
    assert max(img.size) <= 80
    fail(bridge.produto_miniaturas("1"), "INVALID_INPUT")


def test_miniaturas_exige_permissao(bridge, isolated_db):
    fail(bridge.produto_miniaturas([1]), "NOT_AUTHENTICATED")
    login_perfil(bridge, isolated_db, "vendedor")  # sem "editar"
    fail(bridge.produto_miniaturas([1]), "PERMISSION_DENIED")


def test_listar_com_filtros_e_contador(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    inserir_produto(isolated_db, nome="Zeta", categoria="Material")
    inserir_produto(isolated_db, nome="Alfa", categoria="Outro", preco=12.5)
    inserir_produto(isolated_db, nome="Alheio", loja_id=criar_loja(isolated_db))
    r = ok(bridge.produto_listar({}))
    assert [i["nome"] for i in r["itens"]] == ["Alfa", "Zeta"] and r["total"] == 2
    assert r["itens"][0]["preco"] == "12.50"
    assert ok(bridge.produto_listar({"busca": "zet"}))["total"] == 1
    assert ok(bridge.produto_listar({"categoria": "Outro", "limite": 1}))["itens"][0]["nome"] == "Alfa"
    fail(bridge.produto_listar("x"), "INVALID_INPUT")


def test_atualizar_registra_gasto_de_reposicao(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    pid = inserir_produto(isolated_db, nome="Lápis", qtd=10, preco=2.0, custo=1.0)
    dados = {"nome": "Lápis HB", "quantidade": "15", "preco_venda": "3,50", "preco_compra": "1.50", "categoria": "Outro",
             "horas_trabalho": "0", "valor_hora": "0", "margem_pct": "25", "codigo_barras": "999", "lote_serie": "L1"}
    assert ok(bridge.produto_atualizar(pid, dados))["mensagem"] == "Produto atualizado!"
    r = linha(isolated_db, "SELECT nome, quantidade, preco, preco_compra, margem_lucro, codigo_barras, lote_serie, quantidade_inicial FROM produtos WHERE id=?", (pid,))[0]
    assert tuple(r) == ("Lápis HB", 15, 3.5, 1.5, 0.25, "999", "L1", 15)
    g = linha(isolated_db, "SELECT categoria, valor, loja_id FROM gastos")
    assert [tuple(x) for x in g] == [("Reposição de Estoque", 7.5, 1)]
    # sem aumento de estoque: nenhum gasto novo
    ok(bridge.produto_atualizar(pid, {**dados, "quantidade": "15"}))
    assert len(linha(isolated_db, "SELECT id FROM gastos")) == 1


def test_atualizar_valores_invalidos_e_loja_alheia(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    pid = inserir_produto(isolated_db, nome="Lápis")
    alheio = inserir_produto(isolated_db, nome="Alheio", loja_id=criar_loja(isolated_db))
    base = {"nome": "Lápis", "quantidade": "1", "preco_venda": "1", "preco_compra": "0", "categoria": "Outro"}
    fail(bridge.produto_atualizar(pid, {**base, "quantidade": "x"}), "INVALID_INPUT", "Valores inválidos.")
    fail(bridge.produto_atualizar(pid, {**base, "preco_venda": 1.5}), "INVALID_INPUT", "Valores inválidos.")
    fail(bridge.produto_atualizar(alheio, base), "INVALID_INPUT", "Produto não encontrado")
    fail(bridge.produto_remover(alheio), "INVALID_INPUT", "Produto não encontrado")
    assert linha(isolated_db, "SELECT nome FROM produtos WHERE id=?", (alheio,))[0][0] == "Alheio"


def test_remover_produto(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    pid = inserir_produto(isolated_db)
    assert ok(bridge.produto_remover(pid))["mensagem"] == "Item removido!"
    assert linha(isolated_db, "SELECT id FROM produtos") == []


def test_tarefas_listar_atualizar_remover(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    t1 = _tarefa(isolated_db, tarefa="Alta tarefa", prioridade="Alta")
    t2 = _tarefa(isolated_db, tarefa="Baixa tarefa", prioridade="Baixa", status="Concluído")
    alheia = _tarefa(isolated_db, loja_id=criar_loja(isolated_db))
    r = ok(bridge.tarefa_listar({}))
    assert [i["id"] for i in r["itens"]] == [t1, t2] and r["total"] == 2
    assert [i["id"] for i in ok(bridge.tarefa_listar({"status": "Concluído"}))["itens"]] == [t2]
    assert [i["id"] for i in ok(bridge.tarefa_listar({"busca": "baixa"}))["itens"]] == [t2]
    fail(bridge.tarefa_atualizar(t1, {"area_local": "", "tarefa": "x"}), "INVALID_INPUT", "Preencha Área e Tarefa.")
    fail(bridge.tarefa_atualizar(t1, {"area_local": "A", "tarefa": "x", "prioridade": "Urgente"}), "INVALID_INPUT", "inválido")
    fail(bridge.tarefa_atualizar(alheia, {"area_local": "A", "tarefa": "x"}), "INVALID_INPUT", "Tarefa não encontrada")
    fail(bridge.tarefa_remover(alheia), "INVALID_INPUT", "Tarefa não encontrada")
    assert ok(bridge.tarefa_atualizar(t1, {"area_local": "Loja", "tarefa": "Nova", "prioridade": "Média", "status": "Em Progresso"}))["mensagem"] == "Tarefa atualizada!"
    assert tuple(linha(isolated_db, "SELECT area_local, tarefa, prioridade, status FROM estabelecimento WHERE id=?", (t1,))[0]) == ("Loja", "Nova", "Média", "Em Progresso")
    assert ok(bridge.tarefa_remover(t2))["mensagem"] == "Item removido!"
    assert len(linha(isolated_db, "SELECT id FROM estabelecimento")) == 2
